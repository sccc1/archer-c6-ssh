# Reversed format notes

Everything here was recovered from the stock **Archer C6 v2, 1.3.6 (20200902)**
firmware: the compiled LuCI Lua (`usr/lib/lua/luci/model/crypto.lua`,
`.../controller/admin/firmware.lua`, `.../controller/login.lua`,
`.../model/accountmgnt.lua`) and the native `usr/lib/lua/luarsa.so`.

## 1. Which option enables SSH

`/etc/init.d/dropbear` (stock) reads a per-section `RemoteSSH` boolean and
appends `-L` ("enable SSH session login") when truthy:

```sh
config_get_bool val "${section}" RemoteSSH 0
[ "${val}" -eq 1 ] && append args "-L"
```

* 1.3.6: present and active.
* 1.4.1: the block is commented out **and** `-L` is force-stripped
  (`args=$(echo $args | sed "s/-L//g")`).

`RemoteSSH` lives in the `user-config` partition, which materialises as
`/etc/config/dropbear`.

## 2. The configuration backup container

`luci.controller.admin.firmware.config_backup()` builds a tar of per-partition
dumps, then calls `luci.model.crypto.enc_file(tar, out, "0123456789abcdef    ")`.
`crypto.enc_file/dec_file` wrap the native `luarsa.aes_enc_file/aes_dec_file`
(`aes_enc_dec_file`).

```
backup.bin  =  [ u32be org_len ][ u32be 0x0000acac ][ 120 zero bytes ][ AES-128-CBC ]
```

* **Cipher:** AES-128-CBC, **no compression at this layer**; plaintext is
  zero-padded to 16 bytes and the true length is the header's `org_len`.
* **Key:** first 16 bytes of the literal key string → `0123456789abcdef`.
* **IV:** fixed `1234567890abcdef` (built-in 20-byte constant
  `"1234567890abcdef   "` inside `luarsa.so`).
* **Magic:** `0x0000acac`, checked on decrypt (host order; router is big-endian).

`c6cfg.py` implements exactly this.

### Full nesting

```
backup.bin
└─ AES ─► tar1  (GNU/ustar, made with `tar -cf … -C dir .`)
   ├─ ./ori-backup-user-config.bin        gzip ─► tar2
   │                                             └─ tmp/user-config.xml     ← the editable file
   └─ ./ori-backup-certificate.bin        (empty)
```

`decryfile`/`encryfile` in `firmware.lua` are the AES layer; `ori-backup-user-config.bin`
inside the tar is the already-AES-decrypted, still-gzipped payload.

### Restore (from `config_extract`)

The uploaded file is `dec_file`'d, untarred into `/tmp/restore`, then for each
extern partition: `nvrammanager -e -p <part>` (erase) followed by
`nvrammanager -w /tmp/restore/ori-backup-<part>.bin -p <part>` (write).
For `user-config` the payload is re-encrypted (`encryfile`) before writing.
The router then reboots.

## 3. The web UI login (used to automate download/restore)

The UI is TP-Link's "su" framework with a client-side encrypted login:

1. `POST /cgi-bin/luci/;stok=/login?form=auth` with `operation=read`
   → `{ key:[n,e], seq }` — a fresh **512-bit RSA** public key + counter.
2. The client generates a random 16-char AES key/IV, hashes the credentials
   (`MD5(user+password)`) and signs the string
   `k=<key>&i=<iv>&h=<hash>&s=<seq+len>` by RSA-PKCS#1 v1.5 encrypting 53-byte
   chunks (hex).
3. The request body is `sign=<…>&data=<base64(AES-128-CBC(urlencoded payload))>`.
4. The server RSA-decrypts `sign` to recover the AES key + hash, and decrypts
   `data`. The password field itself is also RSA-encrypted (`accountmgnt.check`
   calls `Crypto.decrypt`). Responses are AES-encrypted the same way.

Because this is fiddly to reproduce by hand, the kit drives it with a real
headless Chromium (`web/`).

## 4. Why the reference blogs matter

* The opcode *scrambling* and the ref/sample approach come from Daniel Santos'
  "Unscrambling Lua" (`ulua`). The vendor remaps Lua 5.1 opcodes; a
  known-plaintext attack over `ref` (normally compiled) vs `sample` (vendor)
  recovers the map.
* The idea of forging a config backup to set `RemoteSSH` comes from the Lisenet
  RE200 write-up.

The C6 differs from both: its Lua needed **era-matched references** (LuCI 0.11.1,
not a modern checkout) to un-scramble, its crypto is a native module (no
hardcoded hex key in the Lua), and the backup is a nested tar rather than a
single XML.
