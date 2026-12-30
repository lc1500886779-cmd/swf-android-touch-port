"""v15：神灯开箱种类改为 4 种等概率。
神灯脚本 DoInitAction @5682357 两处（mE / mEII 出箱路径）：
  push 2, push 2, random, add2   (= 2 + random(2) -> 神圣/极品 各50%)
改为
  push 0, push 4, random, add2   (= 0 + random(4) -> 普通/魔法/神圣/极品 各25%)
init2 档位：0普通箱子 1魔法箱子 2神圣箱子 3极品箱子。等长替换，其余字节不动。
"""
import struct, zlib, hashlib, re
SRC='work/v14_final.swf'; DST='work/v15_final.swf'
raw=open(SRC,'rb').read(); data=zlib.decompress(raw[8:])
p=(5+4*(data[0]>>3)+7)//8+4
sc_off=None
while p<len(data)-1:
    cl=struct.unpack('<H',data[p:p+2])[0]; p+=2
    code=cl>>6; ln=cl&0x3f
    if ln==0x3f: ln=struct.unpack('<I',data[p:p+4])[0]; p+=4
    bs=p; body=data[p:p+ln]; p+=ln
    if code==0: break
    if code==59 and bs==5682357:
        sc_off=bs+2; sc=data[bs+2:bs+ln]; break
assert sc is not None
old=bytes.fromhex('960a00070200000007020000003047')
new=bytes.fromhex('960a00070000000007040000003047')
hits=[m.start() for m in re.finditer(re.escape(old), sc)]
print('hits',hits, 'count', len(hits))
assert len(hits)==2
sc2=bytearray(sc)
for h in hits: sc2[h:h+len(old)]=new
assert len(sc2)==len(sc)
data2=data[:sc_off]+bytes(sc2)+data[sc_off+len(sc):]
assert len(data2)==len(data)
out=raw[:3]+bytes([raw[3]])+struct.pack('<I',8+len(data2))+zlib.compress(data2,9)
open(DST,'wb').write(out)
print('written',DST,len(out),'MD5',hashlib.md5(out).hexdigest(),'orig MD5',hashlib.md5(raw).hexdigest())
