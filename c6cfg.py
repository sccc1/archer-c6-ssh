#!/usr/bin/env python3
"""
Archer C6 v2 (stock 1.3.6) config-backup codec.

Reversed from the firmware's native module /usr/lib/lua/luarsa.so
(aes_enc_dec_file) and /usr/lib/lua/luci/controller/admin/firmware.lua.

Backup file layout:
    [ u32be org_len ][ u32be 0x0000acac ][ 120 zero bytes ][ AES-128-CBC ciphertext ]
Ciphertext = AES-128-CBC(zero-padded plaintext, key, iv), no compression.
Key = first 16 bytes of the literal key string ("0123456789abcdef").
IV  = fixed "1234567890abcdef" (built-in const in luarsa.so).
"""
import sys, struct, subprocess

KEY = b"0123456789abcdef"           # from firmware.lua enc_file(..., "0123456789abcdef    ")
IV  = b"1234567890abcdef"           # built-in 20-byte const "1234567890abcdef   " in luarsa.so
MAGIC = 0xACAC
HDRLEN = 128

def _openssl(data, decrypt):
    key = KEY.hex(); iv = IV.hex()
    cmd = ["openssl", "enc", "-aes-128-cbc",
           "-d" if decrypt else "-e", "-K", key, "-iv", iv, "-nopad"]
    p = subprocess.run(cmd, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode != 0:
        raise SystemExit("openssl failed: " + p.stderr.decode(errors="replace"))
    return p.stdout

def decrypt(blob):
    if len(blob) < HDRLEN:
        raise SystemExit("file shorter than %d-byte header" % HDRLEN)
    org_len = struct.unpack(">I", blob[0:4])[0]
    magic   = struct.unpack(">I", blob[4:8])[0]
    if magic != MAGIC:
        raise SystemExit("bad magic 0x%08x (expected 0x%04x) -- wrong key or not a C6 backup" % (magic, MAGIC))
    ct = blob[HDRLEN:]
    if len(ct) % 16:
        raise SystemExit("ciphertext not 16-byte aligned")
    pt = _openssl(ct, decrypt=True)
    return pt[:org_len]

def encrypt(data):
    org_len = len(data)
    pt = data + b"\x00" * ((-len(data)) % 16)
    ct = _openssl(pt, decrypt=False)
    hdr = struct.pack(">II", org_len, MAGIC) + b"\x00" * (HDRLEN - 8)
    return hdr + ct

def main():
    if len(sys.argv) != 4 or sys.argv[1] not in ("decrypt", "encrypt"):
        raise SystemExit("usage: %s {decrypt|encrypt} IN OUT" % sys.argv[0])
    mode, src, dst = sys.argv[1], sys.argv[2], sys.argv[3]
    data = open(src, "rb").read()
    out = decrypt(data) if mode == "decrypt" else encrypt(data)
    open(dst, "wb").write(out)
    print("%s: %d -> %d bytes (%s)" % (mode, len(data), len(out), dst))

if __name__ == "__main__":
    main()
