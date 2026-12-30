# -*- coding: utf-8 -*-
import sys, struct, zlib
sys.path.insert(0,'work')
import dis_avm1 as D
from patch_v29 import scan_script, iter_tags

def get_pool(sc):
    # first constantPool at 0 (or find 0x88)
    if sc[0]!=0x88: return []
    ln=struct.unpack('<H',sc[1:3])[0]; arg=sc[3:3+ln]; cnt=struct.unpack('<H',arg[:2])[0]
    return [p.decode('utf8','replace') for p in arg[2:].split(b'\x00')[:cnt]]

def pushstr(pl, pool):
    out=[]; i=0
    while i<len(pl):
        t=pl[i]; i+=1
        if t==0:
            e=pl.index(b'\x00',i); out.append(repr(pl[i:e].decode('utf8','replace'))); i=e+1
        elif t==7: out.append(str(struct.unpack('<i',pl[i:i+4])[0])); i+=4
        elif t==8: out.append(repr(pool[pl[i]])); i+=1
        elif t==9: out.append(repr(pool[struct.unpack('<H',pl[i:i+2])[0]])); i+=2
        elif t==4: out.append('r%d'%pl[i]); i+=1
        elif t==5: out.append('true' if pl[i] else 'false'); i+=1
        elif t==3: out.append('undef')
        elif t==2: out.append('null')
        elif t==1: out.append('%g'%struct.unpack('<f',pl[i:i+4])[0]); i+=4
        elif t==6: out.append('%g'%struct.unpack('<d',pl[i:i+8])[0]); i+=8
        else: out.append('<?%d>'%t); break
    return ' '.join(out)

def decode_one(sc, s, e, pool):
    ac=sc[s]
    if ac==0x96:
        ln=struct.unpack('<H',sc[s+1:s+3])[0]
        return 'push  '+pushstr(sc[s+3:s+3+ln], pool)
    if ac in (0x99,0x9d):
        ln=struct.unpack('<H',sc[s+1:s+3])[0]
        off=struct.unpack('<h',sc[s+3:s+5])[0]
        return ('jump' if ac==0x99 else 'if')+' -> %d'%((s+3+ln)+off)
    if ac==0x87:
        return 'storeReg %d'%sc[s+3]
    if ac==0x8e:
        return 'defineFunction2 (len %d)'%(e-s)
    return D.OP.get(ac, 'op_%02x'%ac)

def load_script(swffile, needle):
    raw=open(swffile,'rb').read(); data=zlib.decompress(raw[8:])
    for (hdr,code,bs,ln) in iter_tags(data):
        if code in (12,59):
            seg=data[bs:bs+ln]
            if needle in seg:
                sc=bytes(data[bs+2:bs+ln] if code==59 else data[bs:bs+ln])
                # for tag59 skip sprite id at start? find_script usually strips it
                if code==59:
                    # check if sc[0] == 0x88 else skip first 2 bytes
                    if sc[0]!=0x88: sc=bytes(data[bs:bs+ln])[2:]
                return sc
    raise RuntimeError('not found')

def show(sc, lo, hi, filt=None):
    pool=get_pool(sc)
    starts,branches,defs=scan_script(sc)
    lst=sorted(s for s in starts if lo<=s<hi)
    sset=set(lst)
    out=[]
    for s in lst:
        # next global start after s
        bigger=[x for x in starts if x>s]
        e=min(bigger) if bigger else s+1
        t=decode_one(sc,s,e,pool)
        out.append('%5d %s'%(s,t))
    return '\n'.join(out)

def linear_dis(sc, start, end):
    pool=get_pool(sc)
    pos=start
    out=[]
    while pos<end:
        s=pos; ac=sc[pos]; pos+=1
        # arg ops: 0x81..0x8F? Spec: actions with length are >=0x80 (0x80..0xFF except 0x80?)
        if ac>=0x80:
            ln=struct.unpack('<H',sc[pos:pos+2])[0]; pos+=2; arg=sc[pos:pos+ln]; pos+=ln
            if ac==0x8e:
                q=0; z=arg.index(b'\x00',q); nm=arg[q:z].decode('utf8','replace'); q=z+1
                np=struct.unpack('<H',arg[q:q+2])[0]; q+=2; nr=arg[q]; q+=1; fl=struct.unpack('<H',arg[q:q+2])[0]; q+=2
                pl=[]
                for _ in range(np):
                    rr=arg[q]; q+=1; z=arg.index(b'\x00',q); pl.append(arg[q:z].decode('utf8','replace')); q=z+1
                cs=struct.unpack('<H',arg[q:q+2])[0]; q+=2
                body_s=pos; pos+=cs  # skip nested body
                out.append('%5d DEF %r params=%s nregs=%d flags=%04x body=%d..%d'%(s,nm,pl,nr,fl,body_s,pos))
            elif ac==0x96:
                out.append('%5d push  %s'%(s,pushstr(arg,pool)))
            elif ac in (0x99,0x9d):
                off=struct.unpack('<h',arg[:2])[0]
                out.append('%5d %s -> %d'%(s,'jump' if ac==0x99 else 'if',pos+off))
            elif ac==0x87:
                out.append('%5d storeReg %d'%(s,arg[0]))
            elif ac==0x88:
                out.append('%5d constantPool (skip)'%s)
            else:
                out.append('%5d %s (arg len %d)'%(s,D.OP.get(ac,'op_%02x'%ac),ln))
        else:
            out.append('%5d %s'%(s,D.OP.get(ac,'op_%02x'%ac)))
            if ac==0x00:
                # end of script body: keep going only if end given
                pass
    return '\n'.join(out)
