"""Lists what else could be deleted on this PC, best candidates first. Read-only; the Cleanup page shows the same.

Build the scanner first: cargo build --release --manifest-path scanner/Cargo.toml
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from vaultmove.core import reclaim, usage  # noqa: E402


def main():
    exe = reclaim.scanner_path()
    if exe is None:
        sys.exit("The scanner is not built.")
    t = time.time()
    items = reclaim.suggest(exe, uses=usage.app_uses(), opens=usage.file_opens())
    print(f"{time.time() - t:.1f} s")
    for verdict, title in (("delete", "MADE AGAIN WHEN NEEDED"), ("check", "YOUR CALL")):
        group = [i for i in items if i.verdict == verdict]
        print(f"\n{title}: {sum(i.bytes for i in group) / 1e9:.1f} GB in {len(group)}")
        for i in group:
            print(f"{i.score:4.0f} {i.bytes / 1e9:6.2f} GB {i.days:5.0f}d {i.uses:5}x  {i.kind}: {i.path}  {i.name}"
                  f"  {'; '.join(i.notes)}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
