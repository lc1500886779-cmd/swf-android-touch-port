# v14 最终：本地金币商城（铁匠装备 + 巫女药水）
# 铁匠 goods = [Item,...]（直接物品），巫女 goods = [[Item,amount],...]
# 统一成巫女 showStore 要求的 [Item,amount] 数组，再用 巫女.showStore 打开。
import struct, zlib, hashlib
SRC='work/v13_final.swf'; DST='work/v14_final3.swf'
raw=open(SRC,'rb').read(); data=zlib.decompress(raw[8:])
p=(5+4*(data[0]>>3)+7)//8+4
while p<len(data)-1:
    hdr=p; cl=struct.unpack('<H',data[p:p+2])[0]; p+=2
    code=cl>>6; ln=cl&0x3f
    if ln==0x3f: ln=struct.unpack('<I',data[p:p+4])[0]; p+=4
    bs=p; p+=ln
    if code==0: break
    if code==12 and bs==6483037:
        tag_hdr=hdr; tag_body=bs; tag_len=ln; break
sc=bytearray(data[tag_body:tag_body+tag_len])
def pstr(s):
    b=s.encode('utf-8'); return b'\x96'+struct.pack('<H',len(b)+2)+b'\x00'+b+b'\x00'
def pint(n): return b'\x96'+struct.pack('<H',5)+b'\x07'+struct.pack('<i',n)
GETVAR=b'\x1c'; GETMEM=b'\x4e'; SETMEM=b'\x4f'; CALL=b'\x52'; NEWOBJ=b'\x40'; POP=b'\x17'; ADD2=b'\x47'; LESS2=b'\x48'; NOT=b'\x12'; INITARR=b'\x42'; EQUALS2=b'\x49'
def rootvar(): return pstr('_root')+GETVAR
def prop(obj,name): return obj+pstr(name)+GETMEM
def set_prop(name,val): return rootvar()+pstr(name)+val+SETMEM
def new_object(): return pint(0)+pstr('Object')+NEWOBJ
def proto_method(cls,method): return pstr('_global')+GETVAR+pstr(cls)+GETMEM+pstr('prototype')+GETMEM+pstr(method)+GETMEM
def call_with(obj,fn): return obj+pint(1)+fn+pstr('call')+CALL+POP
T1=prop(rootvar(),'__shopTmp')   # 合并后假商店对象
T2=prop(rootvar(),'__shopTmp')   # 临时（复用前先存别处） -> use separate names below
TA=prop(rootvar(),'__shopA')     # 铁匠 fake
TB=prop(rootvar(),'__shopB')     # 巫女 fake
def pget(name): return prop(rootvar(),name)

items=[]
def emit(x): items.append(x)
def label(n): items.append(('label',n))
def iff(n): items.append(('if',n))
def jmp(n): items.append(('jump',n))

UNDEF=b'\x96\x01\x00\x03'
def check_undef(expr):
    emit(expr); emit(UNDEF); emit(EQUALS2); iff('msg')
check_undef(pget('game'))
check_undef(pget('game')+pstr('map')+GETMEM)
P=chr(0)
check_undef(pget('game')+pstr('map')+GETMEM+pstr('player')+GETMEM)
check_undef(pget('game')+pstr('map')+GETMEM+pstr('player')+GETMEM+pstr('money')+GETMEM)
check_undef(pget('game')+pstr('map')+GETMEM+pstr('player')+GETMEM+pstr('chapter')+GETMEM)
check_undef(pget('game')+pstr('map')+GETMEM+pstr('player')+GETMEM+pstr('inventoryList')+GETMEM)
# tmp = new Object(); tmp.goods = []
emit(set_prop('__shopTmp', new_object()))
emit(T1+pstr('goods')+(pint(0)+INITARR)+SETMEM)
# 铁匠 fake + updateStore
emit(set_prop('__shopA', new_object()))
emit(call_with(TA, proto_method('Npc铁匠','updateStore')))
# 巫女 fake + updateStore
emit(set_prop('__shopB', new_object()))
emit(call_with(TB, proto_method('Npc巫女','updateStore')))
# i=0
emit(set_prop('__sI', pint(0)))
# loop A: 铁匠 items 包成 [item, 1]
label('loopA')
emit(pget('__sI')); emit(pget('__shopA')+pstr('goods')+GETMEM+pstr('length')+GETMEM); emit(LESS2); emit(NOT); iff('endA')
# push([a[i], 1]): array literal pushes elem1=1 first, elem0=item, num=2
emit(pint(1))
emit(pget('__shopA')+pstr('goods')+GETMEM+pget('__sI')+GETMEM)
emit(pint(2)+INITARR)
emit(pint(1))                       # argc
emit(T1+pstr('goods')+GETMEM)       # obj = tmp.goods
emit(pstr('push')+CALL+POP)
emit(pget('__sI')+pint(1)+ADD2)
val=items.pop(); emit(rootvar()+pstr('__sI')+val+SETMEM)
jmp('loopA')
label('endA')
# i=0
emit(set_prop('__sI', pint(0)))
# loop B: 巫女 goods 原样 push（已是 [item, amount]）
label('loopB')
emit(pget('__sI')); emit(pget('__shopB')+pstr('goods')+GETMEM+pstr('length')+GETMEM); emit(LESS2); emit(NOT); iff('endB')
emit(pget('__shopB')+pstr('goods')+GETMEM+pget('__sI')+GETMEM)
emit(pint(1))
emit(T1+pstr('goods')+GETMEM)
emit(pstr('push')+CALL+POP)
emit(pget('__sI')+pint(1)+ADD2)
val=items.pop(); emit(rootvar()+pstr('__sI')+val+SETMEM)
jmp('loopB')
label('endB')
# 用巫女.showStore 打开（它认 [item, amount]）
emit(call_with(T1, proto_method('Npc巫女','showStore')))
jmp('end')
label('msg')
emit(pint(2))          # args[1] time
emit(pstr('请先读取进度进入游戏，再点游戏内菜单→装备商店'))  # args[0] msg
emit(pint(2))          # argc
emit(rootvar())        # obj = _root
emit(pstr('newMessage')+CALL+POP)
label('end')

pos=0; labels={}
for it in items:
    if isinstance(it,bytes): pos+=len(it)
    elif it[0]=='label': labels[it[1]]=pos
    else: pos+=5
out=bytearray(); pos=0
for it in items:
    if isinstance(it,bytes): out+=it; pos+=len(it)
    elif it[0]=='label': continue
    else:
        kind,name=it; off=labels[name]-(pos+5)
        out+=bytes([0x9d if kind=='if' else 0x99,0x02,0x00])+struct.pack('<h',off); pos+=5
code=bytes(out)
HDR=1917
assert sc[HDR]==0x8e and sc[HDR+3:HDR+12]==b'showShop\x00'
q=HDR+3+9; nparams=struct.unpack('<H',sc[q:q+2])[0]; q+=2; regs=sc[q]; q+=1; flags=struct.unpack('<H',sc[q:q+2])[0]; q+=2
bs_pos=q; old_bs=struct.unpack('<H',sc[bs_pos:bs_pos+2])[0]; body_start=bs_pos+2; old_end=body_start+old_bs
assert old_bs==103 and sc[old_end]==0x8e
new_sc=sc[:body_start]+code+sc[old_end:]
new_sc[bs_pos:bs_pos+2]=struct.pack('<H',len(code))
new_data=data[:tag_hdr]+struct.pack('<H',(12<<6)|0x3f)+struct.pack('<I',len(new_sc))+bytes(new_sc)+data[tag_body+tag_len:]
outswf=raw[:3]+bytes([raw[3]])+struct.pack('<I',8+len(new_data))+zlib.compress(new_data,9)
open(DST,'wb').write(outswf)
print('code',len(code),'labels',labels,'->',DST,len(outswf),hashlib.md5(outswf).hexdigest())
