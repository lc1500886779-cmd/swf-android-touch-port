# v27（基于 v26c）：在 changeMapFunc（地图脚本 @6075035 的 DoInitAction，body 10839..19172）
# 函数体末尾再插一份「右上角对齐」内联代码（每次换图 miniMap 帧变了之后重新贴边）。
# initUI 里那份（v26c）处理刚进游戏时；这份处理每次切换地图/进地牢。
import struct, zlib, hashlib, sys
DEBUG = len(sys.argv)>1 and sys.argv[1]=='debug'
SRC='work/v26c_diag.swf' if DEBUG else 'work/v26c_final.swf'
DST='work/v27_diag.swf' if DEBUG else 'work/v27_final.swf'
raw=open(SRC,'rb').read(); data=zlib.decompress(raw[8:])

GETVAR,GETMEM,SETMEM,CALL,POP=0x1c,0x4e,0x4f,0x52,0x17
ADD2,SUB=0x47,0x0b
EQ,NOT,IF,UNDEF=0x49,0x12,0x9d,b'\x96\x01\x00\x03'
def pstr(s):
    b=s.encode(); return b'\x96'+struct.pack('<H',len(b)+2)+b'\x00'+b+b'\x00'
def pint(n): return b'\x96\x05\x00\x07'+struct.pack('<i',n)
def gv(n): return pstr(n)+bytes([GETVAR])
def prop(o,n): return o+pstr(n)+bytes([GETMEM])
ROOT=gv('_root'); UI=prop(ROOT,'ui'); MM=prop(UI,'miniMap')
def GETB(f): return ROOT+pint(1)+MM+pstr('getBounds')+bytes([CALL])+pstr(f)+bytes([GETMEM])

items=[]
def emit(x): items.append(x)
def label(n): items.append(('label',n))
def iff(n): items.append(('if',n))
if DEBUG:
    SOL=lambda: pstr('mmdiag')+pint(1)+gv('SharedObject')+pstr('getLocal')+bytes([CALL])
    def put(name, valexpr):
        emit(prop(SOL(),'data')+pstr(name)+valexpr+bytes([SETMEM]))
emit(UI+UNDEF+bytes([EQ])); iff('END')
emit(MM+UNDEF+bytes([EQ])); iff('END')
if DEBUG:
    put('maprun', pint(1)); put('mk', pint(1))
# 直接设 75%（去掉条件跳转，纯顺序执行）
emit(MM+pstr('_xscale')+pint(75)+bytes([SETMEM]))
emit(MM+pstr('_yscale')+pint(75)+bytes([SETMEM]))
if DEBUG: put('mk', pint(2))
emit(MM+pstr('_x')+(prop(MM,'_x')+pint(494)+bytes([ADD2])+GETB('xMax')+bytes([SUB]))+bytes([SETMEM]))
if DEBUG: put('mk', pint(3))
emit(MM+pstr('_y')+(prop(MM,'_y')+pint(6)+bytes([ADD2])+GETB('yMin')+bytes([SUB]))+bytes([SETMEM]))
if DEBUG: put('mk', pint(4))
if DEBUG:
    put('map_mx', prop(MM,'_x')); put('map_my', prop(MM,'_y'))
    put('map_w', prop(MM,'_width')); put('map_xmax', GETB('xMax')); put('map_ymin', GETB('yMin'))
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
code=bytes(bf)
print('map align code',len(code))

# 找地图脚本 tag
p=(5+4*(data[0]>>3)+7)//8+4
found=None
while p<len(data)-1:
    hdr=p; h=struct.unpack('<H',data[p:p+2])[0]; p+=2
    c=h>>6; l=h&0x3f
    if l==0x3f: l=struct.unpack('<I',data[p:p+4])[0]; p+=4
    bs=p; body=data[p:p+l]; p+=l
    if c==0: break
    if c==59 and bs==6075035: found=(hdr,bs,l); break
assert found, 'map script not found'
hdr,bs,l=found
sc=bytearray(body[2:])
assert len(sc)==23848, len(sc)
CLPOS=10837; INS=19172
assert struct.unpack('<H',sc[CLPOS:CLPOS+2])[0]==19172-10839
assert sc[19171]==0x17
sc2=sc[:INS]+code+sc[INS:]
sc2[CLPOS:CLPOS+2]=struct.pack('<H',(19172-10839)+len(code))
newbody=body[:2]+bytes(sc2)
newdata=data[:hdr]+struct.pack('<H',(59<<6)|0x3f)+struct.pack('<I',len(newbody))+newbody+data[bs+l:]
out=raw[:3]+bytes([raw[3]])+struct.pack('<I',8+len(newdata))+zlib.compress(newdata,9)
open(DST,'wb').write(out)
print('written',DST,len(out),hashlib.md5(out).hexdigest())
