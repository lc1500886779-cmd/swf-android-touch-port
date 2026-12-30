import struct, zlib, hashlib, sys
MODE=sys.argv[1] if len(sys.argv)>1 else 'both'
DST=sys.argv[2] if len(sys.argv)>2 else 'work/v14_%s.swf'%MODE
SRC='work/v13_final.swf'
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
GETVAR=b'\x1c'; GETMEM=b'\x4e'; SETMEM=b'\x4f'; CALL=b'\x52'; NEWOBJ=b'\x40'; POP=b'\x17'
def rootvar(): return pstr('_root')+GETVAR
def prop(obj,name): return obj+pstr(name)+GETMEM
def set_prop(name,val): return rootvar()+pstr(name)+val+SETMEM
def new_object(): return pint(0)+pstr('Object')+NEWOBJ
def proto_method(cls,method): return pstr('_global')+GETVAR+pstr(cls)+GETMEM+pstr('prototype')+GETMEM+pstr(method)+GETMEM
def call_with(obj,fn): return obj+pint(1)+fn+pstr('call')+CALL+POP
T1=prop(rootvar(),'__shopTmp'); T2=prop(rootvar(),'__shopTmp2')
code=set_prop('__shopTmp',new_object())
if MODE in ('both','wunv'):
    code+=set_prop('__shopTmp2',new_object())
if MODE=='wunv':
    code+=call_with(T2,proto_method('Npc巫女','updateStore'))
    code+=call_with(T2,proto_method('Npc巫女','showStore'))
else:
    code+=call_with(T1,proto_method('Npc铁匠','updateStore'))
    if MODE in ('both','both_apply','both_loop'):
        code+=call_with(T2,proto_method('Npc巫女','updateStore'))
    if MODE=='both':
        concat=T2+pstr('goods')+GETMEM+pint(1)+T1+pstr('goods')+GETMEM+pstr('concat')+CALL
        code+=T1+pstr('goods')+concat+SETMEM
    elif MODE=='both_apply':
        # Array.prototype.push.apply(tmp.goods, tmp2.goods)
        fn=pstr('Array')+GETVAR+pstr('prototype')+GETMEM+pstr('push')+GETMEM
        code+=T1+pstr('goods')+GETMEM + T2+pstr('goods')+GETMEM + pint(2) + fn + pstr('apply')+CALL+POP
    code+=call_with(T1,proto_method('Npc铁匠','showStore'))
HDR=1917
assert sc[HDR]==0x8e and sc[HDR+3:HDR+12]==b'showShop\x00'
q=HDR+3+9; nparams=struct.unpack('<H',sc[q:q+2])[0]; q+=2; regs=sc[q]; q+=1; flags=struct.unpack('<H',sc[q:q+2])[0]; q+=2
bs_pos=q; old_bs=struct.unpack('<H',sc[bs_pos:bs_pos+2])[0]; body_start=bs_pos+2; old_end=body_start+old_bs
assert old_bs==103 and sc[old_end]==0x8e
new_sc=sc[:body_start]+code+sc[old_end:]
new_sc[bs_pos:bs_pos+2]=struct.pack('<H',len(code))
new_data=data[:tag_hdr]+struct.pack('<H',(12<<6)|0x3f)+struct.pack('<I',len(new_sc))+bytes(new_sc)+data[tag_body+tag_len:]
out=raw[:3]+bytes([raw[3]])+struct.pack('<I',8+len(new_data))+zlib.compress(new_data,9)
open(DST,'wb').write(out)
print('MODE',MODE,'body',len(code),'->',DST,len(out),hashlib.md5(out).hexdigest())
