#!/usr/bin/env python3
"""
patch_config.py - enable (or revert) SSH shell access in a TP-Link Archer C6 v2
config backup, by flipping the Dropbear `RemoteSSH` option.

The backup is  AES(tar( ori-backup-<part>.bin ... ))  where the user-config
member is itself  gzip(tar( tmp/user-config.xml )).  This script walks that
chain, edits only the <dropbear> section, and rebuilds an identical structure.

  add:     <RemoteSSH>on</RemoteSSH>     -> init.d/dropbear appends -L
  revert:  removes that line

Usage:
    ./patch_config.py backup.bin   backup-ssh.bin
    ./patch_config.py backup-ssh.bin backup-restored.bin --revert

Requires: GNU tar + gzip + openssl on PATH (used to reproduce the vendor's
exact archive layout).  Key/IV/header live in c6cfg.py.
"""
import argparse, gzip, os, re, shutil, subprocess, sys, tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import c6cfg  # noqa: E402

DROPBEAR_OPEN = '<dropbear name="dropbear">'
DROPBEAR_CLOSE = '</dropbear>'


def enable_ssh(text, revert=False):
    if revert:
        return re.sub(r'[ \t]*<RemoteSSH>[^<]*</RemoteSSH>\n?', '', text, count=1)
    if '<RemoteSSH>' in text:
        return text  # already enabled
    try:
        start = text.index(DROPBEAR_OPEN)
        end = text.index(DROPBEAR_CLOSE, start)
    except ValueError:
        raise SystemExit("error: <dropbear name=\"dropbear\"> section not found")
    return text[:end] + '<RemoteSSH>on</RemoteSSH>\n' + text[end:]


def _tar(args):
    subprocess.run(["tar"] + args, check=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--revert", action="store_true", help="remove RemoteSSH instead of adding it")
    a = ap.parse_args()

    work = tempfile.mkdtemp(prefix="c6kit.")
    try:
        # 1. decrypt outer layer -> outer tar
        outer = c6cfg.decrypt(open(a.input, "rb").read())
        otar = os.path.join(work, "outer.tar")
        open(otar, "wb").write(outer)

        # 2. extract outer tar
        ext = os.path.join(work, "ext")
        os.makedirs(ext)
        _tar(["-xf", otar, "-C", ext])
        for root, _, files in os.walk(ext):          # vendor stores mode 000
            for f in files:
                os.chmod(os.path.join(root, f), 0o644)

        members = os.listdir(ext)
        uc = next((m for m in members if "user-config" in m), None)
        if not uc:
            raise SystemExit("error: no user-config member in backup (unexpected layout)")
        ucpath = os.path.join(ext, uc)

        # 3. gunzip inner member -> inner tar -> extract -> find xml
        itar = os.path.join(work, "inner.tar")
        open(itar, "wb").write(gzip.decompress(open(ucpath, "rb").read()))
        inner = os.path.join(work, "inner")
        os.makedirs(inner)
        _tar(["-xf", itar, "-C", inner])

        xml = None
        for root, _, files in os.walk(inner):
            for f in files:
                if f.endswith(".xml"):
                    xml = os.path.join(root, f)
        if not xml:
            raise SystemExit("error: user-config.xml not found")

        # 4. edit the dropbear section only
        text = open(xml, encoding="utf-8").read()
        patched = enable_ssh(text, a.revert)
        if patched == text:
            print("note: nothing to change (already in the requested state)")
        open(xml, "w", encoding="utf-8").write(patched)

        # 5. rebuild inner gzip(tar) with the SAME member path, then outer tar.
        #    -b 1 (one 512-byte record) stops GNU tar padding the archive to
        #    10 KiB; --format=gnu matches the vendor's BusyBox tar header.
        rel = os.path.relpath(xml, inner)              # e.g. tmp/user-config.xml
        subprocess.run(["tar", "--format=gnu", "-czf", ucpath, "-b", "1", "-C", inner, rel],
                       check=True)
        newtar = os.path.join(work, "outer.new")
        _tar(["--format=gnu", "-cf", newtar, "-b", "1", "-C", ext, "."])

        # 6. re-encrypt
        out = c6cfg.encrypt(open(newtar, "rb").read())
        open(a.output, "wb").write(out)
        print("wrote %s (%d bytes)" % (a.output, len(out)))
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
