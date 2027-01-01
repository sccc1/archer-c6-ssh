#!/usr/bin/env python3
"""Round-trip test for patch_config.py against a SYNTHETIC backup fixture.

The fixture is generated here, in the shape a real Archer C6 v2 backup takes
(AES container -> tar -> gzip -> tar -> tmp/user-config.xml). No device data is
ever committed or required. Run from the repository root:

    python3 tests/test_roundtrip.py
"""
import gzip, io, pathlib, subprocess, sys, tarfile, tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import c6cfg  # noqa: E402

XML = (
    '<?xml version="1.0" encoding="utf-8"?>\n'
    '<config>\n'
    '<dropbear>\n'
    '<dropbear name="dropbear">\n'
    '<RootPasswordAuth>on</RootPasswordAuth>\n'
    '<Port>22</Port>\n'
    '<SysAccountLogin>off</SysAccountLogin>\n'
    '<PasswordAuth>on</PasswordAuth>\n'
    '</dropbear>\n'
    '</dropbear>\n'
    '</config>\n'
)

UC_MEMBER = "./ori-backup-user-config.bin"
CERT_MEMBER = "./ori-backup-certificate.bin"
XML_MEMBER = "tmp/user-config.xml"


def _tar(members):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.GNU_FORMAT) as t:
        for name, data in members:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o644
            t.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def make_fixture():
    uc = gzip.compress(_tar([(XML_MEMBER, XML.encode())]))
    outer = _tar([(UC_MEMBER, uc), (CERT_MEMBER, b"")])
    return c6cfg.encrypt(outer)


def read_xml(backup_bytes):
    outer = c6cfg.decrypt(backup_bytes)
    with tarfile.open(fileobj=io.BytesIO(outer)) as t:
        uc = t.extractfile(UC_MEMBER).read()
    with tarfile.open(fileobj=io.BytesIO(gzip.decompress(uc))) as t:
        return t.extractfile(XML_MEMBER).read().decode()


def patch(src, dst, *extra):
    subprocess.run([sys.executable, str(ROOT / "patch_config.py"), str(src), str(dst), *extra],
                   check=True, cwd=ROOT)


def main():
    work = pathlib.Path(tempfile.mkdtemp(prefix="c6test."))
    fixture = work / "fixture.bin"
    fixture.write_bytes(make_fixture())

    # fixture starts without the option
    assert "<RemoteSSH>" not in read_xml(fixture.read_bytes())

    # patch adds exactly one line
    patched = work / "patched.bin"
    patch(fixture, patched)
    patched_xml = read_xml(patched.read_bytes())
    assert "<RemoteSSH>on</RemoteSSH>" in patched_xml, "RemoteSSH was not added"
    assert patched_xml.replace("<RemoteSSH>on</RemoteSSH>\n", "") == XML, \
        "patch changed more than the RemoteSSH line"

    # --revert restores the original exactly
    reverted = work / "reverted.bin"
    patch(patched, reverted, "--revert")
    assert read_xml(reverted.read_bytes()) == XML, "revert did not restore the original"

    # the rebuilt outer tar uses the vendor's GNU header and is not padded to 10 KiB
    # (GNU tar's default blocking factor would pad this to 10240; -b 1 must not)
    outer = c6cfg.decrypt(patched.read_bytes())
    assert outer[257:265] == b"ustar  \x00", "unexpected tar magic %r" % outer[257:265]
    assert len(outer) % 512 == 0, "archive is not a whole number of records"
    assert len(outer) % 10240 != 0, "archive looks padded to a 10 KiB boundary (-b 1 not applied?)"

    # codec is a stable round-trip
    assert c6cfg.decrypt(c6cfg.encrypt(outer)) == outer

    print("PASS: patch/revert round-trip, tar header and padding checks all OK")


if __name__ == "__main__":
    main()
