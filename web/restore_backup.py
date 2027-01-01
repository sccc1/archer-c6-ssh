#!/usr/bin/env python3
"""Upload a configuration backup to the Archer C6 and let it reboot.

    ./restore_backup.py backup-ssh.bin --base http://127.0.0.1:8888 --password admin

The router reboots to apply the config; the connection (and any tunnel) drops
for a minute or two.  This writes the given file's contents back to the router,
so keep a copy of the original backup for rollback.
"""
import argparse, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from playwright.sync_api import sync_playwright  # noqa: E402
import c6web  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--base", default="http://127.0.0.1:8888")
    ap.add_argument("--password", default="admin")
    a = ap.parse_args()

    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context()
        pg = ctx.new_page()
        pg.on("dialog", lambda d: d.accept())
        c6web.login(pg, a.base, a.password)
        frame = c6web.open_backup_page(pg)
        frame.set_input_files("#file", a.file)
        pg.wait_for_timeout(800)
        frame.click("#restore")
        pg.wait_for_timeout(3000)
        clicked = False
        for el in pg.locator("button:has-text('Yes')").all():   # confirm dialog
            if el.is_visible():
                el.click()
                clicked = True
                break
        print("restore submitted" if clicked else "warning: confirm button not found")
        pg.wait_for_timeout(15000)
        b.close()


if __name__ == "__main__":
    main()
