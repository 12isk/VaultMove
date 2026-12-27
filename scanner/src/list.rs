//! `--list FOLDER`: every folder's complete listing, for backups. One line per folder, in any order:
//!   "relative\\path" TAB [[name, size, modified, attributes, link tag, is folder], ...]
//! Times are Unix nanoseconds. Names that aren't valid Unicode keep their odd halves as \udXXX.
//!
//! This decides nothing about what is backed up: VaultMove does, from these lines. A folder that could not be
//! read completely gets no line at all, and VaultMove then reads it itself. --skip and --skip-name only save
//! work.

use std::collections::HashSet;
use std::ffi::c_void;
use std::io::Write;
use std::sync::{Condvar, Mutex};

const REPARSE_POINT: u32 = 0x400;
const DIRECTORY: u32 = 0x10;
const OFFLINE: u32 = 0x1000;
const RECALL_ON_OPEN: u32 = 0x4_0000;
const RECALL_ON_DATA_ACCESS: u32 = 0x40_0000;
const NAME_SURROGATE: u32 = 0x2000_0000;
const NO_MORE_FILES: u32 = 18;
const INVALID: isize = -1;

#[repr(C)]
struct FindData {
    attributes: u32,
    created: [u32; 2],
    accessed: [u32; 2],
    written: [u32; 2],
    size_high: u32,
    size_low: u32,
    tag: u32,
    reserved: u32,
    name: [u16; 260],
    short_name: [u16; 14],
}

#[link(name = "kernel32")]
extern "system" {
    fn FindFirstFileExW(path: *const u16, level: i32, data: *mut FindData, op: i32, filter: *const c_void, flags: u32) -> isize;
    fn FindNextFileW(h: isize, data: *mut FindData) -> i32;
    fn FindClose(h: isize) -> i32;
    fn GetLastError() -> u32;
    fn GetModuleHandleW(name: *const u16) -> *mut c_void;
    fn GetProcAddress(module: *mut c_void, name: *const u8) -> *mut c_void;
}

/// Windows disguises OneDrive placeholders as ordinary files unless a program asks to see them.
pub fn expose_placeholders() {
    let ntdll: Vec<u16> = "ntdll.dll\0".encode_utf16().collect();
    // Missing on Windows older than 10 1709, hence the lookup by name.
    unsafe {
        let f = GetProcAddress(GetModuleHandleW(ntdll.as_ptr()), b"RtlSetProcessPlaceholderCompatibilityMode\0".as_ptr());
        if !f.is_null() {
            let f: extern "system" fn(i8) -> i8 = std::mem::transmute(f);
            f(2);
        }
    }
}

fn json(name: &[u16], o: &mut String) {
    o.push('"');
    for c in char::decode_utf16(name.iter().copied()) {
        match c {
            Ok('"') => o.push_str("\\\""),
            Ok('\\') => o.push_str("\\\\"),
            Ok(c) if (c as u32) < 32 => o.push_str(&format!("\\u{:04x}", c as u32)),
            Ok(c) => o.push(c),
            Err(e) => o.push_str(&format!("\\u{:04x}", e.unpaired_surrogate())),
        }
    }
    o.push('"');
}

struct Queue {
    folders: Vec<Vec<u16>>,
    /// Folders queued or being listed. The listing is over at 0.
    open: usize,
}

struct Shared<'a> {
    root: Vec<u16>,
    skip: HashSet<String>,
    skip_names: HashSet<String>,
    queue: Mutex<Queue>,
    wake: Condvar,
    out: Mutex<&'a mut (dyn Write + Send)>,
}

fn lower(name: &[u16]) -> String {
    String::from_utf16_lossy(name).to_lowercase()
}

/// The folder's line and its subfolders, or None when any part could not be read.
fn read(sh: &Shared, rel: &[u16]) -> Option<(String, Vec<Vec<u16>>)> {
    const SEP: u16 = b'\\' as u16;
    let mut path = sh.root.clone();
    if !rel.is_empty() {
        path.extend_from_slice(rel);
        path.push(SEP);
    }
    path.extend([b'*' as u16, 0]);
    let (mut line, mut subs) = (String::new(), Vec::new());
    json(rel, &mut line);
    line.push_str("\t[");
    let mut d: FindData = unsafe { std::mem::zeroed() };
    // Without short names, in large batches.
    let h = unsafe { FindFirstFileExW(path.as_ptr(), 1, &mut d, 0, std::ptr::null(), 2) };
    if h == INVALID {
        return None;
    }
    let mut first = true;
    let ended = loop {
        let name = &d.name[..d.name.iter().position(|&c| c == 0).unwrap_or(d.name.len())];
        if name != [b'.' as u16] && name != [b'.' as u16; 2] {
            let tag = if d.attributes & REPARSE_POINT != 0 { d.tag } else { 0 };
            let folder = d.attributes & DIRECTORY != 0;
            let time = (d.written[1] as i64) << 32 | d.written[0] as i64;
            if !first {
                line.push(',');
            }
            first = false;
            line.push('[');
            json(name, &mut line);
            line.push_str(&format!(
                ",{},{},{},{},{}]",
                (d.size_high as u64) << 32 | d.size_low as u64,
                (time as i128 - 116_444_736_000_000_000) * 100,
                d.attributes, tag, folder as u8
            ));
            let link = d.attributes & REPARSE_POINT != 0 && (tag == 0 || tag & NAME_SURROGATE != 0);
            // Listing an online-only folder may make its provider fetch things: not many at once.
            let online = d.attributes & (OFFLINE | RECALL_ON_OPEN | RECALL_ON_DATA_ACCESS) != 0;
            if folder && !link && !online && !sh.skip_names.contains(&lower(name)) {
                let mut sub = Vec::with_capacity(rel.len() + 1 + name.len());
                if !rel.is_empty() {
                    sub.extend_from_slice(rel);
                    sub.push(SEP);
                }
                sub.extend_from_slice(name);
                if sh.skip.is_empty() || !sh.skip.contains(&lower(&sub)) {
                    subs.push(sub);
                }
            }
        }
        if unsafe { FindNextFileW(h, &mut d) } == 0 {
            break unsafe { GetLastError() };
        }
    };
    unsafe { FindClose(h) };
    line.push_str("]\n");
    (ended == NO_MORE_FILES).then_some((line, subs))
}

fn work(sh: &Shared) {
    loop {
        let rel = {
            let mut q = sh.queue.lock().unwrap();
            loop {
                if let Some(f) = q.folders.pop() {
                    break f;
                }
                if q.open == 0 {
                    return;
                }
                q = sh.wake.wait(q).unwrap();
            }
        };
        let mut subs = Vec::new();
        if let Some((line, found)) = read(sh, &rel) {
            subs = found;
            if sh.out.lock().unwrap().write_all(line.as_bytes()).is_err() {
                std::process::exit(1); // nobody is listening any more
            }
        }
        let mut q = sh.queue.lock().unwrap();
        q.open = q.open + subs.len() - 1;
        q.folders.append(&mut subs);
        drop(q);
        sh.wake.notify_all();
    }
}

/// `root` in its \\?\ form. `skip`: paths relative to it.
pub fn list(root: &str, skip: &[String], skip_names: &[String], threads: usize, out: &mut (dyn Write + Send)) {
    let mut wide: Vec<u16> = root.encode_utf16().collect();
    if !root.ends_with('\\') {
        wide.push(b'\\' as u16);
    }
    let sh = Shared {
        root: wide,
        skip: skip.iter().map(|s| s.to_lowercase()).collect(),
        skip_names: skip_names.iter().map(|s| s.to_lowercase()).collect(),
        queue: Mutex::new(Queue { folders: vec![Vec::new()], open: 1 }),
        wake: Condvar::new(),
        out: Mutex::new(out),
    };
    std::thread::scope(|s| {
        for _ in 0..threads {
            s.spawn(|| work(&sh));
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::tests::{put, tmp};
    use std::fs;

    fn run(d: &std::path::Path, skip: &[&str], names: &[&str]) -> Vec<String> {
        let own = |v: &[&str]| v.iter().map(|s| s.to_string()).collect::<Vec<_>>();
        let mut out = Vec::new();
        list(&format!(r"\\?\{}", d.display()), &own(skip), &own(names), 8, &mut out);
        let mut lines: Vec<String> = String::from_utf8(out).unwrap().lines().map(String::from).collect();
        lines.sort();
        lines
    }

    #[test]
    fn every_folder_gets_one_complete_line() {
        assert_eq!(std::mem::size_of::<FindData>(), 592);
        let d = tmp("list");
        put(&d, "a/b/one.bin", 100);
        put(&d, "a/two.bin", 20);
        fs::create_dir(d.join("empty")).unwrap();
        let ls = run(&d, &[], &[]);
        assert_eq!(ls.len(), 4, "{ls:?}");
        assert!(ls.iter().any(|l| l.starts_with("\"a\\\\b\"\t[[\"one.bin\",100,")), "{ls:?}");
        assert!(ls.contains(&"\"empty\"\t[]".to_string()), "{ls:?}");
        fs::remove_dir_all(d).unwrap();
    }

    #[test]
    fn skipped_folders_are_named_but_not_listed() {
        let d = tmp("listskip");
        put(&d, "Node_Modules/x", 1);
        put(&d, "p/Vault/x", 1);
        let ls = run(&d, &[r"P\vault"], &["node_modules"]);
        assert_eq!(ls.len(), 2, "{ls:?}");
        assert!(ls.iter().any(|l| l.contains("[\"Node_Modules\",0,")));
        fs::remove_dir_all(d).unwrap();
    }

    #[test]
    fn a_missing_folder_gets_no_line() {
        assert!(run(std::path::Path::new(r"C:\no such folder"), &[], &[]).is_empty());
    }

    #[test]
    fn broken_unicode_survives() {
        let mut o = String::new();
        json(&[0x61, 0xd800, 0x62, 0x09], &mut o);
        assert_eq!(o, "\"a\\ud800b\\u0009\"");
    }
}
