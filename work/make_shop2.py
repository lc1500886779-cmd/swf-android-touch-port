import struct, zlib, hashlib
SRC='work/v13_final.swf'; DST='work/v14_loop.swf'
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
GETVAR=b'\x1c'; GETMEM=b'\x4e'; SETMEM=b'\x4f'; CALL=b'\x52'; NEWOBJ=b'\x40'; POP=b'\x17'; ADD2=b'\x47'; LESS2=b'\x48'; NOT=b'\x12'
def rootvar(): return pstr('_root')+GETVAR
def prop(obj,name): return obj+pstr(name)+GETMEM
def set_prop(name,val): return rootvar()+pstr(name)+val+SETMEM
def new_object(): return pint(0)+pstr('Object')+NEWOBJ
def proto_method(cls,method): return pstr('_global')+GETVAR+pstr(cls)+GETMEM+pstr('prototype')+GETMEM+pstr(method)+GETMEM
def call_with(obj,fn): return obj+pint(1)+fn+pstr('call')+CALL+POP
T1=prop(rootvar(),'__shopTmp'); T2=prop(rootvar(),'__shopTmp2')
def pget(name): return prop(rootvar(),name)  # _root[name]

items=[]  # bytes or ('label',n) / ('if',n) / ('jump',n)

def emit(x): items.append(x)
def label(n): items.append(('label',n))
def iff(n): items.append(('if',n))
def jmp(n): items.append(('jump',n))

# setup
emit(set_prop('__shopTmp', new_object()))
emit(call_with(T1, proto_method('Npc铁匠','updateStore')))
emit(set_prop('__shopTmp2', new_object()))
emit(call_with(T2, proto_method('Npc巫女','updateStore')))
# __sA = tmp.goods ; __sB = tmp2.goods ; __sI = 0
emit(set_prop('__sA', T1+pstr('goods')+GETMEM))
emit(set_prop('__sB', T2+pstr('goods')+GETMEM))
emit(set_prop('__sI', pint(0)))
label('loop')
# if (!(i < b.length)) goto end
emit(pget('__sI'))
emit(pget('__sB')+pstr('length')+GETMEM)
emit(LESS2)
emit(NOT)
iff('end')
# a.push(b[i])
emit(pget('__sB')+pget('__sI')+GETMEM)      # arg0 = b[i]  (obj then key -> getMember)
emit(pint(1))                               # argc
emit(pget('__sA'))                          # obj = a
emit(pstr('push')+CALL+POP)
# i = i + 1
emit(pget('__sI')+pint(1)+ADD2)
# setMember needs [obj,name,value]; compute by emitting obj/name before value -> handled manually:
# remove last emitted value and build properly:
val=items.pop()
emit(rootvar()+pstr('__sI')+val+SETMEM)
jmp('loop')
label('end')
# show
emit(call_with(T1, proto_method('Npc铁匠','showStore')))

# assemble
pos=0; out=bytearray(); labels={}
# first pass sizes
for it in items:
    if isinstance(it,bytes): pos+=len(it)
    elif it[0]=='label': labels[it[1]]=pos
    else: pos+=5
pos=0
for it in items:
    if isinstance(it,bytes): out+=it; pos+=len(it)
    elif it[0]=='label': continue
    else:
        kind,name=it; tgt=labels[name]; off=tgt-(pos+5)
        op=0x9d if kind=='if' else 0x99
        out+=bytes([op,0x02,0x00])+struct.pack('<h',off); pos+=5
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
