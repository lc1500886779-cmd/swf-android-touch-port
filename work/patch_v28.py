# v28（基于 v26c）：initUI 末尾代码保留（首次 75% + 初始对齐），
# 再给 ui.miniMap.onEnterFrame 挂一个匿名函数：每帧把右边缘贴 494、上边缘贴 6。
# 这样换图 gotoAndStop 改了 miniMap 帧/尺寸后自动重新贴边（无需定时器/改地图脚本）。
import struct, zlib, hashlib, sys
DEBUG = len(sys.argv)>1 and sys.argv[1]=='debug'
SRC='work/v26c_diag.swf' if DEBUG else 'work/v26c_final.swf'
DST='work/v28_diag.swf' if DEBUG else 'work/v28_final.swf'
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

def assemble(items):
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
    return bytes(bf)

# ---- 每帧函数体 ----
fitems=[]
def f_emit(x): fitems.append(x)
def f_label(n): fitems.append(('label',n))
def f_iff(n): fitems.append(('if',n))
f_emit(UI+UNDEF+bytes([EQ])); f_iff('END')
f_emit(MM+UNDEF+bytes([EQ])); f_iff('END')
f_emit(MM+pstr('_x')+(prop(MM,'_x')+pint(494)+bytes([ADD2])+GETB('xMax')+bytes([SUB]))+bytes([SETMEM]))
f_emit(MM+pstr('_y')+(prop(MM,'_y')+pint(6)+bytes([ADD2])+GETB('yMin')+bytes([SUB]))+bytes([SETMEM]))
if DEBUG:
    # 探针：回调执行过就记一笔（不 flush，靠自动保存）
    SOLL=(pstr('mmdiag')+pint(1)+gv('SharedObject')+pstr('getLocal')+bytes([CALL])
          +pstr('data')+bytes([GETMEM]))
    f_emit(SOLL+pstr('ent')+pint(1)+bytes([SETMEM]))
    f_emit(pint(0)+pstr('mmdiag')+pint(1)+gv('SharedObject')+pstr('getLocal')+bytes([CALL])+pstr('flush')+bytes([CALL,POP]))
f_label('END')
f_emit(b'\x00')
fbody=assemble(fitems)
fmeta=b'\x00'+struct.pack('<H',0)+bytes([0])+struct.pack('<H',0)
fn=bytes([0x8e])+struct.pack('<H',len(fmeta)+2)+fmeta+struct.pack('<H',len(fbody))+fbody
print('onEnterFrame fn bytes', len(fn))

# ---- 在 v26c 的 initUI 插入段（以 mmdiag/run 开头那段）末尾追加挂载 ----
# 找到 initUI 的 code_length 字段并取体尾；直接用同样方法重算
sc=None
p=(5+4*(data[0]>>3)+7)//8+4
while p<len(data)-1:
    hdr=p; h=struct.unpack('<H',data[p:p+2])[0]; p+=2
    c=h>>6; l=h&0x3f
    if l==0x3f: l=struct.unpack('<I',data[p:p+4])[0]; p+=4
    bs=p; body=data[p:p+l]; p+=l
    if c==0: break
    if c==12 and bs==6809148: tag_hdr=hdr; tag_len=l; break
sc=body
i=sc.find(b'initUI\x00'); j=sc.rfind(b'\x8e', max(0,i-4), i)
name_end=sc.index(b'\x00', j+3)
clpos=name_end+1+2+1+2
code_len=struct.unpack('<H',sc[clpos:clpos+2])[0]
body_start=clpos+2; body_end=body_start+code_len
print('initUI j',j,'code_len',code_len,'body',body_start,body_end)
# 我们 v26c 的插入段最后是 ..., flush, pop, then (label END) ; 结尾在 body_end。
# 在 body_end 前插入挂载语句： ui.miniMap.onEnterFrame = fn
attach = MM + pstr('onEnterFrame') + fn + bytes([SETMEM])
sc2=bytearray(sc[:body_end])+attach+bytearray(sc[body_end:])
sc2[clpos:clpos+2]=struct.pack('<H',code_len+len(attach))
new_sc=bytes(sc2)
newdata=data[:tag_hdr]+struct.pack('<H',(12<<6)|0x3f)+struct.pack('<I',len(new_sc))+new_sc+data[bs+tag_len:]
out=raw[:3]+bytes([raw[3]])+struct.pack('<I',8+len(newdata))+zlib.compress(newdata,9)
open(DST,'wb').write(out)
print('attach',len(attach),'->',DST,len(out),hashlib.md5(out).hexdigest())
