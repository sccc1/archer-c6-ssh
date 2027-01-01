#!/usr/bin/env python3
"""Minimal Lua 5.1 bytecode disassembler for vendor (non-standard header) chunks.

Reads a file whose opcodes have already been un-scrambled (identity map).
Prints a luac -l style listing with strings shown exactly (no stripping).
"""
import sys

NAMES = ["MOVE","LOADK","LOADBOOL","LOADNIL","GETUPVAL","GETGLOBAL","GETTABLE",
"SETGLOBAL","SETUPVAL","SETTABLE","NEWTABLE","SELF","ADD","SUB","MUL","DIV",
"MOD","POW","UNM","NOT","LEN","CONCAT","JMP","EQ","LT","LE","TEST","TESTSET",
"CALL","TAILCALL","RETURN","FORLOOP","FORPREP","TFORLOOP","SETLIST","CLOSE",
"CLOSURE","VARARG"]
TYPES = ["ABC","ABx","ABC","ABC","ABC","ABx","ABC","ABx","ABC","ABC","ABC","ABC",
"ABC","ABC","ABC","ABC","ABC","ABC","ABC","ABC","ABC","ABC","AsBx","ABC","ABC",
"ABC","ABC","ABC","ABC","ABC","ABC","ABC","AsBx","AsBx","ABC","ABC","ABC","ABx","ABC"]

class Reader:
    def __init__(self, b):
        self.b = b
        self.i = 0
    def u8(self):
        v = self.b[self.i]; self.i += 1; return v
    def u32(self):
        v = int.from_bytes(self.b[self.i:self.i+4], 'little'); self.i += 4; return v
    def s32(self):
        v = int.from_bytes(self.b[self.i:self.i+4], 'little', signed=True); self.i += 4; return v
    def string(self):
        size = int.from_bytes(self.b[self.i:self.i+4], 'little'); self.i += 4
        if size == 0:
            return ""
        s = self.b[self.i:self.i+size]
        self.i += size
        return s

def decode(r, depth=0):
    """Return a proto dict."""
    src = r.string()
    line_defined = r.s32()
    last_line = r.s32()
    nup = r.u8()
    nparams = r.u8()
    vararg = r.u8()
    maxstack = r.u8()
    ninstr = r.s32()
    instrs = []
    for _ in range(ninstr):
        code = r.u32()
        op = code & 0x3F
        a = (code >> 6) & 0xFF
        c = (code >> 14) & 0x1FF
        b = (code >> 23) & 0x1FF
        bx = (code >> 14) & 0x3FFFF
        sbx = bx - 131071
        instrs.append((op, a, b, c, bx, sbx))
    nconst = r.s32()
    consts = []
    for _ in range(nconst):
        t = r.u8()
        if t == 0:
            consts.append(("nil", None))
        elif t == 1:
            consts.append(("bool", r.u8() != 0))
        elif t == 3:
            import struct
            consts.append(("num", struct.unpack('<d', r.b[r.i:r.i+8])[0])); r.i += 8
        elif t == 4:
            consts.append(("str", r.string()))
        else:
            consts.append(("int", r.s32()))
    nprotos = r.s32()
    protos = [decode(r, depth+1) for _ in range(nprotos)]
    # debug: lines
    n = r.s32()
    for _ in range(n):
        r.u32()
    # locals
    n = r.s32()
    locals_ = []
    for _ in range(n):
        name = r.string(); spc = r.s32(); epc = r.s32()
        locals_.append((name, spc, epc))
    # upvalues
    n = r.s32()
    ups = [r.string() for _ in range(n)]
    return dict(src=src, line=line_defined, lastline=last_line, nup=nup,
                nparams=nparams, vararg=vararg, maxstack=maxstack,
                instrs=instrs, consts=consts, protos=protos, locals=locals_, ups=ups)

def kshow(consts, idx):
    if idx is None or idx >= len(consts):
        return "?"
    t, v = consts[idx]
    if t == "str":
        return '"%s"' % v.decode('latin1')
    if t == "num":
        return repr(v)
    if t == "bool":
        return "true" if v else "false"
    if t == "nil":
        return "nil"
    return repr(v)

def rk(consts, x):
    if x & 0x100:
        return "K%d(%s)" % (x & 0xFF, kshow(consts, x & 0xFF))
    return "R%d" % x

def disas_proto(p, idx, out):
    out.append("function #%s  params=%d upvals=%d maxstack=%d lines %d..%d" %
               (idx, p["nparams"], p["nup"], p["maxstack"], p["line"], p["lastline"]))
    if p["src"]:
        out.append("  source: %r" % p["src"])
    for i, (t, v) in enumerate(p["consts"]):
        if t == "str":
            out.append("  K%-3d = %s" % (i, kshow(p["consts"], i)))
    for i, u in enumerate(p["ups"]):
        out.append("  upval %d = %r" % (i, u))
    for addr, (op, a, b, c, bx, sbx) in enumerate(p["instrs"]):
        name = NAMES[op]
        tp = TYPES[op]
        if tp == "ABC":
            arg = "R%d %s %s" % (a, rk(p["consts"], b), rk(p["consts"], c))
            if name in ("LOADK",):
                pass
            if name in ("GETGLOBAL","SETGLOBAL"):
                pass
            if name in ("GETTABLE","SETTABLE"):
                pass
        elif tp == "ABx":
            if name in ("LOADK","GETGLOBAL","SETGLOBAL","CLOSURE"):
                arg = "R%d K%d(%s)" % (a, bx, kshow(p["consts"], bx))
            else:
                arg = "R%d %d" % (a, bx)
        else:
            arg = "R%d %d" % (a, sbx)
        out.append("  %04d  %-10s %s" % (addr+1, name, arg))
    for i, sub in enumerate(p["protos"]):
        out.append("")
        disas_proto(sub, "%s.%d" % (idx, i), out)

def main():
    data = open(sys.argv[1], "rb").read()
    r = Reader(data)
    assert data[:4] == b"\x1bLua", "not lua bytecode"
    r.i = 4
    ver = r.u8(); fmt = r.u8(); endian = r.u8(); isz = r.u8(); ssz = r.u8()
    insz = r.u8(); numsz = r.u8(); integral = r.u8()
    sys.stderr.write("header: ver=%d fmt=%d endian=%d int=%d size_t=%d instr=%d number=%d integral=%d\n"
                     % (ver, fmt, endian, isz, ssz, insz, numsz, integral))
    p = decode(r)
    out = []
    disas_proto(p, 0, out)
    sys.stdout.write("\n".join(out) + "\n")

if __name__ == "__main__":
    main()
