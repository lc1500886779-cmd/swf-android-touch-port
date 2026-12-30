# v26c：把内联定位代码插到主脚本 initUI 函数体末尾（end 之前）。
# 依据：Ruffle 对 DefineFunction2 的声明长度要求 = 头部(name+2+1+2+2)；我们旧钩子(尾插)不可靠；
# 脚本末尾/开头时机 ui 还没建；initUI 是 UI 初始化函数，里面已大量使用 _root.ui.miniMap。
import struct, zlib, hashlib, sys
DEBUG = len(sys.argv)>1 and sys.argv[1]=='debug'
SRC='work/v25_minimap.swf'; DST='work/v26c_diag.swf' if DEBUG else 'work/v26c_final.swf'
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

# 找 initUI 的 defineFunction2
i=sc.find(b'initUI\x00')
assert i>0
j=sc.rfind(b'\x8e', max(0,i-4), i)
print('initUI name at',i,'0x8e at',j, sc[j:j+20].hex(' '))
assert sc[j]==0x8e
decl=struct.unpack('<H',sc[j+1:j+3])[0]
# 头部：name\0 ... nparams u16 regs u8 flags u16 [params] code_len u16
# nparams 应为 0（dis 里是 params=[]）
name_end=sc.index(b'\x00', j+3)
nparams=struct.unpack('<H',sc[name_end+1:name_end+3])[0]
assert nparams==0, nparams
clpos=name_end+1+2+1+2
code_len=struct.unpack('<H',sc[clpos:clpos+2])[0]
body_start=clpos+2; body_end=body_start+code_len
print('decl',decl,'code_len',code_len,'body',body_start,body_end,'last byte',hex(sc[body_end-1]))
# 注意：这版脚本里 initUI 体末尾直接是 pop（无显式 ActionEnd），紧随其后是 newMessage 的 defineFunction2。
# 所以插在 body_end 位置，并把 code_len 加上插入长度 —— 新代码就是 initUI 体的一部分。
assert sc[body_end]==0x8e
INS=body_end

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
    put('run', pint(1))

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
code=bytes(bf)

sc2=bytearray(sc[:INS])+code+bytearray(sc[INS:])
# 更新 code_length
sc2[clpos:clpos+2]=struct.pack('<H',code_len+len(code))
new_sc=bytes(sc2)
new_data=data[:tag_hdr]+struct.pack('<H',(12<<6)|0x3f)+struct.pack('<I',len(new_sc))+new_sc+data[bs+tag_len:]
out=raw[:3]+bytes([raw[3]])+struct.pack('<I',8+len(new_data))+zlib.compress(new_data,9)
open(DST,'wb').write(out)
print('code',len(code),'->',DST,len(out),hashlib.md5(out).hexdigest())
