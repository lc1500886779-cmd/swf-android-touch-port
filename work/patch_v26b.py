# v26b（基于 v25）：把内联定位代码插进主脚本「开头常量池之后」（实测脚本末尾到不了/会中断）。
# 末尾不写 ActionEnd（落到 END 标签后直接接游戏原代码继续执行）。
import struct, zlib, hashlib, sys
DEBUG = len(sys.argv)>1 and sys.argv[1]=='debug'
SRC='work/v25_minimap.swf'; DST='work/v26_diag.swf' if DEBUG else 'work/v26_final.swf'
raw=open(SRC,'rb').read(); data=zlib.decompress(raw[8:])
p=(5+4*(data[0]>>3)+7)//8+4
while p<len(data)-1:
    hdr=p; cl=struct.unpack('<H',data[p:p+2])[0]; p+=2
    code=cl>>6; ln=cl&0x3f
    if ln==0x3f: ln=struct.unpack('<I',data[p:p+4])[0]; p+=4
    bs=p; body=data[p:p+ln]; p+=ln
    if code==0: break
    if code==12 and bs==6809148: tag_hdr=hdr; tag_len=ln; break
sc=body
# 常量池（第一个 action）之后
assert sc[0]==0x88
cplen=struct.unpack('<H',sc[1:3])[0]
ins=3+cplen
print('insert at', ins, 'head', sc[:ins].hex(' '))

GETVAR,GETMEM,SETMEM,CALL,POP=0x1c,0x4e,0x4f,0x52,0x17
ADD2,SUB=0x47,0x0b
EQ,NOT,IF,JUMP,UNDEF=0x49,0x12,0x9d,0x99,b'\x96\x01\x00\x03'
def pstr(s):
    b=s.encode(); return b'\x96'+struct.pack('<H',len(b)+2)+b'\x00'+b+b'\x00'
def pint(n): return b'\x96\x05\x00\x07'+struct.pack('<i',n)
def gv(n): return pstr(n)+bytes([GETVAR])
def prop(o,n): return o+pstr(n)+bytes([GETMEM])
ROOT=gv('_root'); UI=prop(ROOT,'ui'); MM=prop(UI,'miniMap')
def BOUNDS(): return ROOT+pint(1)+MM+pstr('getBounds')+bytes([CALL])
def GETB(f): return BOUNDS()+pstr(f)+bytes([GETMEM])

items=[]
def emit(x): items.append(x)
def label(n): items.append(('label',n))
def iff(n): items.append(('if',n))

if DEBUG:
    SOL=lambda: pstr('mmdiag')+pint(1)+gv('SharedObject')+pstr('getLocal')+bytes([CALL])
    def put(name, valexpr):
        emit(prop(SOL(),'data')+pstr(name)+valexpr+bytes([SETMEM]))
    put('alive', pint(1))

emit(UI+UNDEF+bytes([EQ])); iff('END')
emit(MM+UNDEF+bytes([EQ])); iff('END')
if DEBUG:
    put('ui_x', prop(UI,'_x')); put('ui_y', prop(UI,'_y'))
    put('ui_w', prop(UI,'_width')); put('ui_xs', prop(UI,'_xscale'))
    put('mm_x0', prop(MM,'_x')); put('mm_y0', prop(MM,'_y'))
    put('mm_w', prop(MM,'_width')); put('mm_h', prop(MM,'_height'))
    put('mm_xs0', prop(MM,'_xscale'))
    put('b_xMax0', GETB('xMax')); put('b_xMin0', GETB('xMin'))
    put('b_yMax0', GETB('yMax')); put('b_yMin0', GETB('yMin'))
emit(MM+pstr('_xscale')+pint(75)+bytes([SETMEM]))
emit(MM+pstr('_yscale')+pint(75)+bytes([SETMEM]))
emit(MM+pstr('_x')+(prop(MM,'_x')+pint(494)+bytes([ADD2])+GETB('xMax')+bytes([SUB]))+bytes([SETMEM]))
emit(MM+pstr('_y')+(prop(MM,'_y')+pint(6)+bytes([ADD2])+GETB('yMin')+bytes([SUB]))+bytes([SETMEM]))
if DEBUG:
    put('mm_x1', prop(MM,'_x')); put('mm_y1', prop(MM,'_y'))
    put('b_xMax1', GETB('xMax')); put('b_yMin1', GETB('yMin'))
    emit(pint(0)+SOL()+pstr('flush')+bytes([CALL,POP]))
label('END')

pos=0; labels={}
for it in items:
    if isinstance(it,bytes): pos+=len(it)
    elif it[0]=='label': labels[it[1]]=pos
    else: pos+=5
bf=bytearray(); pos=0
for it in items:
    if isinstance(it,bytes): bf+=it; pos+=len(it)
    elif it[0]=='label': continue
    else:
        kind,name=it
        off=labels[name]-(pos+5)
        bf+=bytes([IF,0x02,0x00])+struct.pack('<h',off); pos+=5
code=bytes(bf)   # 不含 ActionEnd

new_sc=sc[:ins]+code+sc[ins:]
new_data=data[:tag_hdr]+struct.pack('<H',(12<<6)|0x3f)+struct.pack('<I',len(new_sc))+new_sc+data[bs+tag_len:]
out=raw[:3]+bytes([raw[3]])+struct.pack('<I',8+len(new_data))+zlib.compress(new_data,9)
open(DST,'wb').write(out)
print('code',len(code),'script',len(sc),'->',len(new_sc),'written',DST,len(out),hashlib.md5(out).hexdigest())
