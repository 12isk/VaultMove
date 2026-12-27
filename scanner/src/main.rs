//! Read-only parallel folder scan. Prints one JSON object per line:
//!   {"t":"d",...}  every folder of at least --min-dir bytes, with totals of everything below it
//!   {"t":"f",...}  every file of at least --min-file bytes
//!   {"t":"end",...} counters
//!
//! Only folders are listed; no file is ever opened, so last-access times stay as they are. Links and
//! junctions are not followed. Cloud-only files count as 0 bytes. Times are Unix seconds.
//! `used` is the newest of created, written and accessed. Backups and antivirus also read files, so an old
//! `used` means "not opened since", while a recent one proves nothing.
//!
//! With --list it prints complete folder listings instead: see list.rs.

mod list;

use std::collections::HashSet;
use std::fs;
use std::io::{BufWriter, Write};
use std::os::windows::fs::MetadataExt;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, AtomicUsize, Ordering::*};
use std::sync::{Arc, Condvar, Mutex};
use std::time::{SystemTime, UNIX_EPOCH};

const OFFLINE: u32 = 0x1000;
const RECALL_ON_DATA_ACCESS: u32 = 0x40_0000;
const DAY: i64 = 86_400;
/// Tool output: its age says nothing about when the project around it was last worked on.
const GENERATED: [&str; 9] =
    ["node_modules", ".next", ".git", "venv", ".venv", "__pycache__", "target", ".gradle", ".turbo"];

#[derive(Default, Clone)]
struct Totals {
    bytes: u64,
    files: u64,
    written: i64,
    used: i64,
    /// Newest write outside GENERATED folders.
    source: i64,
    /// Bytes in files not used for 90 and 365 days.
    cold90: u64,
    cold365: u64,
}

impl Totals {
    fn add(&mut self, o: &Totals, generated: bool) {
        self.bytes += o.bytes;
        self.files += o.files;
        self.written = self.written.max(o.written);
        self.used = self.used.max(o.used);
        if !generated {
            self.source = self.source.max(o.source);
        }
        self.cold90 += o.cold90;
        self.cold365 += o.cold365;
    }
}

struct Node {
    path: PathBuf,
    parent: Option<Arc<Node>>,
    generated: bool,
    totals: Mutex<Totals>,
    /// Subfolders not finished yet, plus one for the folder's own listing.
    pending: AtomicUsize,
}

struct Shared {
    queue: Mutex<Vec<Arc<Node>>>,
    wake: Condvar,
    /// Folders queued or being listed. The scan is over at 0.
    open: AtomicUsize,
    skip: HashSet<String>,
    min_dir: u64,
    min_file: u64,
    now: i64,
    dirs: AtomicU64,
    denied: AtomicU64,
}

fn unix(filetime: u64) -> i64 {
    (filetime / 10_000_000) as i64 - 11_644_473_600
}

fn shown(p: &Path) -> String {
    let s = p.to_string_lossy();
    s.strip_prefix(r"\\?\").unwrap_or(&s).to_string()
}

fn json(s: &str) -> String {
    let mut o = String::with_capacity(s.len() + 8);
    o.push('"');
    for c in s.chars() {
        match c {
            '"' => o.push_str("\\\""),
            '\\' => o.push_str("\\\\"),
            c if (c as u32) < 32 => o.push_str(&format!("\\u{:04x}", c as u32)),
            c => o.push(c),
        }
    }
    o.push('"');
    o
}

fn list(sh: &Shared, node: &Arc<Node>, out: &mut Vec<String>) {
    let mut own = Totals::default();
    let mut subs = Vec::new();
    sh.dirs.fetch_add(1, Relaxed);
    match fs::read_dir(&node.path) {
        Err(_) => {
            sh.denied.fetch_add(1, Relaxed);
        }
        Ok(entries) => {
            for e in entries.flatten() {
                // On Windows both come from the listing itself: no extra call per file.
                let (Ok(kind), Ok(m)) = (e.file_type(), e.metadata()) else { continue };
                if kind.is_symlink() {
                    continue;
                }
                if kind.is_dir() {
                    let path = e.path();
                    if sh.skip.contains(&shown(&path).to_lowercase()) {
                        continue;
                    }
                    let name = e.file_name().to_string_lossy().to_lowercase();
                    subs.push(Arc::new(Node {
                        path,
                        parent: Some(node.clone()),
                        generated: GENERATED.contains(&name.as_str()),
                        totals: Mutex::default(),
                        pending: AtomicUsize::new(1),
                    }));
                    continue;
                }
                let cloud = m.file_attributes() & (OFFLINE | RECALL_ON_DATA_ACCESS) != 0;
                let bytes = if cloud { 0 } else { m.file_size() };
                let written = unix(m.last_write_time());
                // Dates in the future are clock mistakes; treat them as "now".
                let used = written.max(unix(m.last_access_time())).max(unix(m.creation_time())).min(sh.now);
                own.bytes += bytes;
                own.files += 1;
                own.written = own.written.max(written.min(sh.now));
                own.used = own.used.max(used);
                if sh.now - used > 90 * DAY {
                    own.cold90 += bytes;
                }
                if sh.now - used > 365 * DAY {
                    own.cold365 += bytes;
                }
                if bytes >= sh.min_file {
                    out.push(format!(
                        "{{\"t\":\"f\",\"p\":{},\"b\":{},\"w\":{},\"u\":{}}}",
                        json(&shown(&e.path())), bytes, written, used
                    ));
                }
            }
        }
    }
    own.source = own.written;
    node.totals.lock().unwrap().add(&own, false);
    if !subs.is_empty() {
        // Count the children before any of them can finish.
        node.pending.fetch_add(subs.len(), SeqCst);
        sh.open.fetch_add(subs.len(), SeqCst);
        sh.queue.lock().unwrap().append(&mut subs);
        sh.wake.notify_all();
    }
    finish(sh, node.clone(), out);
}

/// Whoever finishes the last child of a folder reports it and adds it to its parent.
fn finish(sh: &Shared, mut node: Arc<Node>, out: &mut Vec<String>) {
    while node.pending.fetch_sub(1, SeqCst) == 1 {
        let t = node.totals.lock().unwrap().clone();
        if t.bytes >= sh.min_dir {
            out.push(format!(
                "{{\"t\":\"d\",\"p\":{},\"b\":{},\"n\":{},\"w\":{},\"u\":{},\"s\":{},\"c90\":{},\"c365\":{}}}",
                json(&shown(&node.path)), t.bytes, t.files, t.written, t.used, t.source, t.cold90, t.cold365
            ));
        }
        let Some(parent) = node.parent.clone() else { return };
        parent.totals.lock().unwrap().add(&t, node.generated);
        node = parent;
    }
}

fn work(sh: &Shared) -> Vec<String> {
    let mut out = Vec::new();
    loop {
        let node = {
            let mut q = sh.queue.lock().unwrap();
            loop {
                if let Some(n) = q.pop() {
                    break n;
                }
                if sh.open.load(SeqCst) == 0 {
                    return out;
                }
                q = sh.wake.wait(q).unwrap();
            }
        };
        list(sh, &node, &mut out);
        if sh.open.fetch_sub(1, SeqCst) == 1 {
            // Take the lock so that no thread can miss this between its check and its wait.
            let _q = sh.queue.lock().unwrap();
            sh.wake.notify_all();
        }
    }
}

fn scan(roots: &[String], skip: &[String], min_dir: u64, min_file: u64, threads: usize) -> (Vec<String>, u64, u64) {
    let nodes: Vec<_> = roots
        .iter()
        .map(|r| {
            // The \\?\ form allows paths over 260 characters.
            let r = r.replace('/', "\\");
            let long = if r.starts_with(r"\\") { r } else { format!(r"\\?\{r}") };
            Arc::new(Node {
                path: PathBuf::from(long),
                parent: None,
                generated: false,
                totals: Mutex::default(),
                pending: AtomicUsize::new(1),
            })
        })
        .collect();
    let sh = Shared {
        open: AtomicUsize::new(nodes.len()),
        queue: Mutex::new(nodes),
        wake: Condvar::new(),
        skip: skip.iter().map(|s| s.replace('/', "\\").to_lowercase()).collect(),
        min_dir,
        min_file,
        now: SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_secs() as i64,
        dirs: AtomicU64::new(0),
        denied: AtomicU64::new(0),
    };
    let lines = std::thread::scope(|s| {
        let hs: Vec<_> = (0..threads).map(|_| s.spawn(|| work(&sh))).collect();
        hs.into_iter().flat_map(|h| h.join().unwrap()).collect()
    });
    (lines, sh.dirs.load(SeqCst), sh.denied.load(SeqCst))
}

fn main() {
    let (mut roots, mut skip, mut skip_names, mut listing) = (Vec::new(), Vec::new(), Vec::new(), false);
    let (mut min_dir, mut min_file) = (50_000_000u64, 50_000_000u64);
    let mut threads = std::thread::available_parallelism().map_or(4, |n| n.get());
    let mut args = std::env::args().skip(1);
    while let Some(a) = args.next() {
        let mut value = || args.next().unwrap_or_else(|| usage(&a));
        match a.as_str() {
            "--list" => listing = true,
            "--skip" => skip.push(value()),
            "--skip-name" => skip_names.push(value()),
            "--min-dir" => min_dir = value().parse().unwrap_or_else(|_| usage(&a)),
            "--min-file" => min_file = value().parse().unwrap_or_else(|_| usage(&a)),
            "--threads" => threads = value().parse().unwrap_or_else(|_| usage(&a)),
            _ if a.starts_with("--") => usage(&a),
            _ => roots.push(a),
        }
    }
    if roots.is_empty() {
        usage("no folder given");
    }
    if listing {
        if roots.len() != 1 {
            usage("--list takes one folder");
        }
        list::expose_placeholders();
        let mut o = BufWriter::with_capacity(1 << 20, std::io::stdout());
        list::list(&roots[0], &skip, &skip_names, threads.clamp(1, 64), &mut o);
        if o.flush().is_err() {
            std::process::exit(1);
        }
        return;
    }
    let (lines, dirs, denied) = scan(&roots, &skip, min_dir, min_file, threads.clamp(1, 64));
    let mut o = BufWriter::new(std::io::stdout().lock());
    for l in &lines {
        let _ = writeln!(o, "{l}");
    }
    let _ = writeln!(o, "{{\"t\":\"end\",\"dirs\":{dirs},\"denied\":{denied}}}");
}

fn usage(what: &str) -> ! {
    eprintln!("{what}\nusage: vaultmove-scan FOLDER... [--skip FOLDER] [--min-dir BYTES] [--min-file BYTES] [--threads N]\n       vaultmove-scan --list FOLDER [--skip RELATIVE] [--skip-name NAME] [--threads N]");
    std::process::exit(2)
}

#[cfg(test)]
mod tests {
    use super::*;

    pub fn tmp(name: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("vmscan-{}-{name}", std::process::id()));
        let _ = fs::remove_dir_all(&d);
        fs::create_dir_all(&d).unwrap();
        d
    }

    pub fn put(d: &Path, rel: &str, n: usize) {
        let p = d.join(rel);
        fs::create_dir_all(p.parent().unwrap()).unwrap();
        fs::write(p, vec![0u8; n]).unwrap();
    }

    fn line<'a>(ls: &'a [String], end: &str) -> &'a str {
        ls.iter().find(|l| l.contains(&format!("{end}\",\"b\""))).unwrap_or_else(|| panic!("{end} missing in {ls:?}"))
    }

    #[test]
    fn totals_include_every_subfolder_and_are_reported_once() {
        let d = tmp("totals");
        put(&d, "a/b/c/one.bin", 100);
        put(&d, "a/two.bin", 20);
        put(&d, "three.bin", 3);
        let (ls, dirs, denied) = scan(&[d.to_string_lossy().into()], &[], 1, 100, 8);
        assert_eq!((dirs, denied), (4, 0));
        assert_eq!(ls.len(), 5, "4 folders and 1 large file: {ls:?}");
        assert!(line(&ls, "totals").contains("\"b\":123,\"n\":3"));
        assert!(line(&ls, "\\\\a").contains("\"b\":120,\"n\":2"));
        fs::remove_dir_all(d).unwrap();
    }

    #[test]
    fn many_folders_never_hang_or_lose_bytes() {
        let d = tmp("many");
        for i in 0..400 {
            put(&d, &format!("{}/{}/f", i % 20, i), 10);
        }
        for threads in [1, 2, 16, 64] {
            let (ls, ..) = scan(&[d.to_string_lossy().into()], &[], 4000, u64::MAX, threads);
            assert_eq!(ls.len(), 1);
            assert!(ls[0].contains("\"b\":4000,\"n\":400"), "{ls:?}");
        }
        fs::remove_dir_all(d).unwrap();
    }

    #[test]
    fn skipped_and_missing_folders() {
        let d = tmp("skip");
        put(&d, "keep/f", 5);
        put(&d, "Secret/f", 50);
        let secret = d.join("secret").to_string_lossy().to_string();
        let (ls, _, denied) = scan(&[d.to_string_lossy().into(), r"C:\no such folder".into()], &[secret], 1, 1000, 4);
        assert_eq!(denied, 1);
        assert!(line(&ls, "skip").contains("\"b\":5,"));
        fs::remove_dir_all(d).unwrap();
    }

    #[test]
    fn junctions_are_not_followed() {
        let d = tmp("junction");
        put(&d, "real/f", 7);
        let ok = std::process::Command::new("cmd")
            .args(["/c", "mklink", "/J"]).arg(d.join("link")).arg(d.join("real")).output().unwrap();
        assert!(ok.status.success());
        let (ls, ..) = scan(&[d.to_string_lossy().into()], &[], 1, 1000, 4);
        assert!(line(&ls, "junction").contains("\"b\":7,\"n\":1"), "{ls:?}");
        fs::remove_dir(d.join("link")).unwrap();
        fs::remove_dir_all(d).unwrap();
    }

    #[test]
    fn generated_folders_do_not_make_a_project_look_recent() {
        let d = tmp("source");
        put(&d, "src.js", 5);
        put(&d, "node_modules/x.js", 5);
        let old = SystemTime::now() - std::time::Duration::from_secs(200 * 86_400);
        fs::File::options().write(true).open(d.join("src.js")).unwrap().set_modified(old).unwrap();
        let (ls, ..) = scan(&[d.to_string_lossy().into()], &[], 1, 1000, 2);
        let l = line(&ls, "source");
        let get = |k: &str| l.split(&format!("\"{k}\":")).nth(1).unwrap().split(',').next().unwrap().parse::<i64>().unwrap();
        assert!(get("w") - get("s") > 199 * DAY, "{l}");
        fs::remove_dir_all(d).unwrap();
    }

    #[test]
    fn json_escapes() {
        assert_eq!(json("a\"b\\c\n\u{e9}"), "\"a\\\"b\\\\c\\u000a\u{e9}\"");
    }
}
