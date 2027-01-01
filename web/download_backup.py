#!/usr/bin/env python3
"""Download the current configuration backup from the Archer C6 web UI.

    ./download_backup.py --base http://127.0.0.1:8888 --password admin --out backup.bin

Useful when the router is reached through a reverse SSH tunnel
(e.g. `ssh -R 127.0.0.1:8888:192.168.1.1:80 user@server`).
"""
import argparse, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from playwright.sync_api import sync_playwright  # noqa: E402
import c6web  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8888")
    ap.add_argument("--password", default="admin")
    ap.add_argument("--out", default="backup.bin")
    a = ap.parse_args()

    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(accept_downloads=True)
        pg = ctx.new_page()
        pg.on("dialog", lambda d: d.accept())
        c6web.login(pg, a.base, a.password)
        frame = c6web.open_backup_page(pg)
        with pg.expect_download(timeout=90000) as di:
            frame.click("#backup")
        di.value.save_as(a.out)
        print("saved %s (from %s)" % (a.out, di.value.suggested_filename))
        b.close()


if __name__ == "__main__":
    main()
