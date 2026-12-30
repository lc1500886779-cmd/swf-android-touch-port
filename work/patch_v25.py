# v25（基于 v24）：小地图 75% + 右上角对齐。
# 直接重建 v24 里那个已生效的 __zoomMiniMap 函数体（它是脚本里最后一个函数）：
#   保留原守卫写法；缩放不变；用 getBounds(_root) 取实际边界，把右边缘贴到舞台 500 宽 - 6、
#   上边缘贴到 6。每秒执行一次，幂等（已对齐时位移为 0）。
import struct, zlib, hashlib
SRC='work/v24_minimap.swf'; DST='work/v25_minimap.swf'
raw=open(SRC,'rb').read(); data=zlib.decompress(raw[8:])
p=(5+4*(data[0]>>3)+7)//8+4
while p<len(data)-1:
    hdr=p; cl=struct.unpack('<H',data[p:p+2])[0]; p+=2
    code=cl>>6; ln=cl&0x3f
    if ln==0x3f: ln=struct.unpack('<I',data[p:p+4])[0]; p+=4
    bs=p; body=data[p:p+ln]; p+=ln
    if code==0: break
    if code==12 and bs==6809148: tag_hdr=hdr; tag_len=ln; break
sc=bytearray(body)

# 校验 v24 当前函数结构
assert sc[1154073]==0x8e
assert struct.unpack('<H',sc[1154074:1154076])[0]==19
assert sc[1154076:1154090]==b'__zoomMiniMap\x00'
assert sc[1154090:1154095]==b'\x00\x00\x00\x00\x00'   # nparams=0, regs=0, flags=0
old_bodies=struct.unpack('<H',sc[1154095:1154097])[0]
assert old_bodies==239, old_bodies
BODY_START=1154097; BODY_END=BODY_START+old_bodies
assert sc[BODY_END]==0x4F   # setMember after defineFunction2

GETVAR,GETMEM,SETMEM,CALL,POP=0x1C,0x4E,0x4F,0x52,0x17
ADD2,SUB=0x47,0x0B
EQ,NOT,IF,JUMP,UNDEF=0x49,0x12,0x9D,0x99,b'\x96\x01\x00\x03'
def sr(r): return b'\x87\x01\x00'+bytes([r])
def pstr(s):
    b=s.encode(); return b'\x96'+struct.pack('<H',len(b)+2)+b'\x00'+b+b'\x00'
def pint(n): return b'\x96\x05\x00\x07'+struct.pack('<i',n)
def preg(r): return b'\x96\x02\x00\x04'+bytes([r])
def gv(n): return pstr(n)+bytes([GETVAR])
def prop(o,n): return o+pstr(n)+bytes([GETMEM])
ROOT=gv('_root'); UI=prop(ROOT,'ui'); MM=prop(UI,'miniMap')

items=[]
def emit(x): items.append(x)
def label(n): items.append(('label',n))
def iff(n): items.append(('if',n))

emit(UI+UNDEF+bytes([EQ,NOT])); iff('END')
emit(MM+UNDEF+bytes([EQ,NOT])); iff('END')
emit(prop(MM,'_xscale')+pint(75)+bytes([EQ])); iff('POS')
emit(MM+pstr('_xscale')+pint(75)+bytes([SETMEM]))
emit(MM+pstr('_yscale')+pint(75)+bytes([SETMEM]))
label('POS')
# reg1 = mm.getBounds(_root)
emit(ROOT+pint(1)+MM+pstr('getBounds')+bytes([CALL])+sr(1))
# mm._x = mm._x + 494 - b.xMax
emit(MM+pstr('_x')+(prop(MM,'_x')+pint(494)+bytes([ADD2])+prop(preg(1),'xMax')+bytes([SUB]))+bytes([SETMEM]))
# mm._y = mm._y + 6 - b.yMin
emit(MM+pstr('_y')+(prop(MM,'_y')+pint(6)+bytes([ADD2])+prop(preg(1),'yMin')+bytes([SUB]))+bytes([SETMEM]))
label('END')
emit(b'\x00')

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
        bf+=bytes([IF if kind=='if' else JUMP,0x02,0x00])+struct.pack('<h',off); pos+=5
new_body=bytes(bf)

# 重建：header 里 regs 改为 2；bodySize 改；body 替换
new_sc=bytes(sc[:1154092])+bytes([0x02])+bytes(sc[1154093:1154095])+struct.pack('<H',len(new_body))+new_body+bytes(sc[BODY_END:])
assert len(new_sc)==len(sc)+(len(new_body)-old_bodies)+(1154092-1154092)
new_data=data[:tag_hdr]+struct.pack('<H',(12<<6)|0x3f)+struct.pack('<I',len(new_sc))+new_sc+data[bs+tag_len:]
out=raw[:3]+bytes([raw[3]])+struct.pack('<I',8+len(new_data))+zlib.compress(new_data,9)
open(DST,'wb').write(out)
print('new_body',len(new_body),'old',old_bodies,'script',len(sc),'->',len(new_sc))
print('written',DST,len(out),'MD5',hashlib.md5(out).hexdigest())
