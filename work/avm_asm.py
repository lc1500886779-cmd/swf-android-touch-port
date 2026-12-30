# -*- coding: utf-8 -*-
"""极简 AVM1 汇编器 + 反汇编打印（供 patch_v29 等复用）"""
import struct

def push(*toks):
    payload = b''.join(toks)
    return b'\x96' + struct.pack('<H', len(payload)) + payload
def ts(s): return b'\x00' + s.encode('utf-8') + b'\x00'
def ti(n): return b'\x07' + struct.pack('<i', n)
def tr(r): return b'\x04' + bytes([r])
def tdbl(x): return b'\x06' + struct.pack('<d', x)
TUNDEF = b'\x03'; TNULL = b'\x02'; TTRUE = b'\x05\x01'; TFALSE = b'\x05\x00'
GETVAR=0x1c; GETMEM=0x4e; SETMEM=0x4f; CALL=0x52; CALLFN=0x3d; POP=0x17
ADD2=0x47; LESS2=0x48; EQ2=0x49; STREQ=0x66; NOT=0x12; GT=0x67; MUL=0x0c; INC=0x50; RANDOM=0x30; RET=0x3e
NEWOBJ=0x40; INITARR=0x42; DUP=0x4c; SWAP=0x4d; DEL=0x3a; TYPEOF=0x44

def store(r): return b'\x87\x01\x00' + bytes([r])

class Asm:
    def __init__(self): self.items=[]
    def raw(self,b): self.items.append(('raw', bytes(b)))
    def label(self,n): self.items.append(('label', n))
    def jmp(self,n): self.items.append(('jmp', n))
    def iff(self,n): self.items.append(('if', n))
    def build(self):
        labels={}; pos=0
        for k,v in self.items:
            if k=='raw': pos+=len(v)
            elif k=='label': labels[v]=pos
            elif k in ('jmp','if'): pos+=5
        out=bytearray(); pos=0
        for k,v in self.items:
            if k=='raw': out+=v; pos+=len(v)
            elif k=='label': pass
            else:
                off=labels[v]-(pos+5)
                assert -32768<=off<=32767, (v,off)
                out+=bytes([0x99 if k=='jmp' else 0x9d])+b'\x02\x00'+struct.pack('<h',off); pos+=5
        return bytes(out)

def fn2(params, regs, flags, body):
    """params: [(reg, name)]; anonymous name '' (pushed on stack at runtime)"""
    meta = b'\x00' + struct.pack('<H', len(params)) + bytes([regs]) + struct.pack('<H', flags)
    for r,n in params:
        meta += bytes([r]) + n.encode('utf-8') + b'\x00'
    return bytes([0x8e]) + struct.pack('<H', len(meta)+2) + meta + struct.pack('<H', len(body)) + body

# --------- 反汇编打印（仅用于自检） ---------
OPN={0x00:'end',0x04:'nextFrame',0x05:'prevFrame',0x06:'play',0x07:'stop',0x0c:'multiply',0x0e:'equals',0x12:'not',0x17:'pop',
0x1c:'getVariable',0x1d:'setVariable',0x21:'stringAdd',0x30:'random',0x3a:'delete',0x3d:'callFunction',0x3e:'return',
0x40:'newObject',0x42:'initArray',0x44:'typeof',0x47:'add2',0x48:'less2',0x49:'equals2',0x4c:'dup',0x4e:'getMember',0x4f:'setMember',
0x50:'increment',0x52:'callMethod',0x66:'strictEquals',0x67:'greater',0x87:'storeReg',0x8e:'defineFunction2',0x96:'push',0x99:'jump',0x9d:'if'}
SIMPLE={0x00,0x04,0x05,0x06,0x07,0x0c,0x0e,0x12,0x17,0x1c,0x1d,0x21,0x30,0x3a,0x3d,0x3e,0x40,0x42,0x44,0x47,0x48,0x49,0x4c,0x4e,0x4f,0x50,0x52,0x66,0x67}
def _toks(arg):
    out=[]; i=0
    while i<len(arg):
        t=arg[i]; i+=1
        if t==0:
            e=arg.index(b'\x00',i); out.append(repr(arg[i:e].decode('utf-8','replace'))); i=e+1
        elif t==1: out.append('%g'%struct.unpack('<f',arg[i:i+4])[0]); i+=4
        elif t==2: out.append('null')
        elif t==3: out.append('undefined')
        elif t==4: out.append('r%d'%arg[i]); i+=1
        elif t==5: out.append('true' if arg[i] else 'false'); i+=1
        elif t==6: out.append('%g'%struct.unpack('<d',arg[i:i+8])[0]); i+=8
        elif t==7: out.append(str(struct.unpack('<i',arg[i:i+4])[0])); i+=4
        elif t==8: out.append('"c%d"'%arg[i]); i+=1
        elif t==9: out.append('"c%d"'%struct.unpack('<H',arg[i:i+2])[0]); i+=2
        else: out.append('<?%d>'%t); break
    return ' '.join(out)
def dump(sc, start=0, end=None):
    end = len(sc) if end is None else end
    pos=start
    while pos<end:
        s=pos; ac=sc[pos]; pos+=1
        if ac in SIMPLE:
            print('%5d %s'%(s,OPN.get(ac,hex(ac))))
            if ac==0: pass
        elif ac==0x87:
            ln=struct.unpack('<H',sc[pos:pos+2])[0]; pos+=2; a=sc[pos:pos+ln]; pos+=ln
            print('%5d storeReg %d'%(s,a[0]))
        elif ac in (0x96,):
            ln=struct.unpack('<H',sc[pos:pos+2])[0]; pos+=2; a=sc[pos:pos+ln]; pos+=ln
            print('%5d push  %s'%(s,_toks(a)))
        elif ac in (0x99,0x9d):
            ln=struct.unpack('<H',sc[pos:pos+2])[0]; pos+=2
            a=sc[pos:pos+ln]; pos+=ln
            off=struct.unpack('<h',a[:2])[0]
            print('%5d %s -> %d'%(s,'jump' if ac==0x99 else 'if',pos+off))
        elif ac==0x8e:
            ln=struct.unpack('<H',sc[pos:pos+2])[0]; pos+=2; base=pos; a=sc[pos:pos+ln]; pos+=ln
            q=0; z=a.index(b'\x00',q); name=a[q:z].decode('utf8','replace'); q=z+1
            np_=struct.unpack('<H',a[q:q+2])[0]; q+=2; nr=a[q]; q+=1; fl=struct.unpack('<H',a[q:q+2])[0]; q+=2
            pl=[]
            for _ in range(np_):
                rr=a[q]; q+=1; z=a.index(b'\x00',q); pl.append((rr,a[q:z].decode('utf8','replace'))); q=z+1
            cs=struct.unpack('<H',a[q:q+2])[0]; q+=2
            print('%5d DEF %r regs=%d flags=%04x params=%s body=%d..%d'%(s,name,nr,fl,pl,base+q,base+q+cs))
            dump(sc, base+q, base+q+cs)
            pos=base+q+cs
        else:
            print('%5d ??%02x'%(s,ac)); break
