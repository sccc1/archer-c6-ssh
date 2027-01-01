# Archer C6 v2 — SSH enablement toolkit

[![test](https://github.com/sccc1/archer-c6-ssh/actions/workflows/test.yml/badge.svg)](https://github.com/sccc1/archer-c6-ssh/actions/workflows/test.yml)

Tools to reproduce the write-up **[Getting a root shell on a TP-Link Archer C6](https://midnightroot.com/archer-c6-ssh/)**:
give a stock Archer C6 v2 (firmware **1.3.6**) an interactive root SSH shell by
forging the router's own configuration backup. No flashing required.

The post explains how everything was reversed — un-scrambling the vendor's LuCI
Lua, reading the native `luarsa.so` crypto module, and the web UI's RSA+AES
login. This repository is the resulting code.

## Scope and safety

* Tested on **personally owned hardware** with existing administrative access,
  on a LAN. Use it the same way.
* It works **only on the 1.3.6 firmware line**, and it works *because* of a
  shared, hardcoded backup key ([CVE-2026-89052](https://www.cve.org/CVERecord?id=CVE-2026-89052)).
  Newer firmware removes the option and rotates the key.
* Do **not** leave an affected router facing the internet. If yours is exposed,
  update it. See the [vendor advisory](https://www.tp-link.com/en/support/faq/5356/).
* Keep a copy of your original backup. It is a full rollback.

## Files

| File | Purpose |
| --- | --- |
| `c6cfg.py` | Codec for the backup container: `decrypt` / `encrypt` (AES-128-CBC with the `[len][0xacac]` header). |
| `patch_config.py` | Walks the nested archive, adds (or `--revert`s) `<RemoteSSH>on</RemoteSSH>`, and rebuilds it. |
| `disas.py` | Disassembler for the un-scrambled vendor bytecode (the token that ends the reversing loop). |
| `web/c6web.py` | Playwright helpers to log in and open the Backup & Restore page. |
| `web/download_backup.py` | Log in and download the current backup. |
| `web/restore_backup.py` | Log in, upload a backup, confirm the reboot. |
| `NOTES-format.md` | The reversed formats: backup container, nesting, restore path, and the web login. |

## Quick start

```sh
# requirements: GNU tar, gzip, openssl, python3
# optional (browser helpers): pip install playwright && playwright install chromium

# 0) get a current backup (via the web UI, or the helper)
./web/download_backup.py --base http://192.168.1.1 --password 'YOUR-WEB-PASSWORD' --out backup.bin

# 1) patch it — adds only <RemoteSSH>on</RemoteSSH> to the dropbear section
./patch_config.py backup.bin backup-ssh.bin
./c6cfg.py decrypt backup-ssh.bin check.tar && tar tvf check.tar   # sanity check

# 2) restore it via System Tools -> Backup & Restore -> Restore (the router reboots)
./web/restore_backup.py backup-ssh.bin --base http://192.168.1.1 --password 'YOUR-WEB-PASSWORD'

# 3) test from a LAN host — password is the web UI password
ssh admin@192.168.1.1
```

Reached through a reverse SSH tunnel from a machine on the LAN? Point the
helpers at the forwarded port with `--base http://127.0.0.1:8888`.

## How it works, in one breath

The backup is `AES( tar( ori-backup-<partition>.bin ... ) )`, where the
`user-config` member is itself `gzip( tar( tmp/user-config.xml ) )`. The
encryption is AES-128-CBC, key `0123456789abcdef`, IV `1234567890abcdef`, behind
a 128-byte header carrying the length and the magic `0xacac`. Adding
`RemoteSSH` to the dropbear section makes `/etc/init.d/dropbear` append `-L`,
which is what lets Dropbear accept an interactive session.

`NOTES-format.md` has the full detail, and the write-up walks through how each
piece was recovered.

## Credits

* Daniel Santos, *Unscrambling Lua* — the opcode-scrambling obfuscation and the
  known-plaintext technique: <https://vovohelo.medium.com/unscrambling-lua-7bccb3d5660>
* Lisenet, *Gaining SSH Access to TP-Link RE200* — the `RemoteSSH`-in-a-backup
  approach: <https://www.lisenet.com/2023/gaining-ssh-access-to-tp-link-re200-wi-fi-range-extender/>

## License

MIT — see [LICENSE](LICENSE).
