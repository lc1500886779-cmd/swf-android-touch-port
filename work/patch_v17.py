"""v17：修掉铁匠商店装备品质判定的死分支，让中间档出现。
铁匠脚本（DoAction @6123063，updateStore 内）：
  r8 = random(100)
  if r8 < 15 -> reg7=2 (高档)
  else if r8 < 10 -> reg7=1 (中档)   ← 死分支：能走到这里时 r8>=15，永远不小于 10
  else -> reg7=0 (低档)
修复：把第二个阈值 10 改成 35，变为：
  <15 → 2（15%）  [15,35) → 1（20%）  >=35 → 0（65%）
等长替换，只改 push int 的 1 个字节：0x0a → 0x23。
"""
import struct, zlib, hashlib
SRC='work/v16_final.swf'; DST='work/v17_final.swf'
raw=open(SRC,'rb').read(); data=zlib.decompress(raw[8:])
p=(5+4*(data[0]>>3)+7)//8+4
while p<len(data)-1:
    cl=struct.unpack('<H',data[p:p+2])[0]; p+=2
    code=cl>>6; ln=cl&0x3f
    if ln==0x3f: ln=struct.unpack('<I',data[p:p+4])[0]; p+=4
    bs=p; body=data[p:p+ln]; p+=ln
    if code==0: break
    if code==59 and bs==6123063:
        off=bs+2; sc=body[2:]; break
assert sc
old=bytes.fromhex('9607000408070a000000')
new=bytes.fromhex('96070004080723000000')
hits=sc.count(old)
# 还需要保证后面跟的是 48 12 9d（less2/not/if）而不是别的用途
import re
hits=[m.start() for m in re.finditer(re.escape(old), sc) if sc[m.end():m.end()+3]==bytes.fromhex('48129d')]
print('hits',hits); assert len(hits)==1
h=hits[0]
sc2=bytearray(sc); sc2[h:h+len(old)]=new
data2=data[:off]+bytes(sc2)+data[off+len(sc):]
assert len(data2)==len(data)
out=raw[:3]+bytes([raw[3]])+struct.pack('<I',8+len(data2))+zlib.compress(data2,9)
open(DST,'wb').write(out)
print('written',DST,len(out),'MD5',hashlib.md5(out).hexdigest())
