"""v13：修复 v8 把「装备分支公共出口」改成落入杂货段导致的“箱子只出杂货/药水、不出装备”。
根因（Chest.randomItem @6269194 脚本内）：
  15708  jump +886 -> 16599（返回装备）  被 v8 改成 jump +0 -> 15713（杂货段）
  所有装备分支（武器/盾/衣/盔/手/靴/带/镯/链/Ring）都跳到 15708，于是造好的装备被杂货覆盖。
修复：
  1) 15708 恢复原跳转 99 02 00 76 03（jump 到 16599 返回）
  2) 15598 的 If（reg4 != 12 时跳走）目标从 15708 改为 15713：
     9d 02 00 69 00 -> 9d 02 00 6e 00；这样只有 reg4==11 落杂货，Ring(reg4==12) 正常返回。
"""
import struct, zlib, hashlib
SRC='work/v12_final.swf'; DST='work/v13_final.swf'
raw=open(SRC,'rb').read()
data=zlib.decompress(raw[8:])
p=(5+4*(data[0]>>3)+7)//8+4
sc=None; base=None
while p<len(data)-1:
    cl=struct.unpack('<H',data[p:p+2])[0]; p+=2
    code=cl>>6; ln=cl&0x3f
    if ln==0x3f: ln=struct.unpack('<I',data[p:p+4])[0]; p+=4
    bs=p; body=data[p:p+ln]; p+=ln
    if code==0: break
    if code==59 and bs==6269194:
        base=bs+2; sc=bytearray(body[2:]); break
assert sc is not None
E=[(15598,'9d02006900','9d02006e00','if(target 15708->15713)'),
   (15708,'9902000000','9902007603','jump(target 15713->16599)')]
for off,old,new,desc in E:
    o=bytes.fromhex(old); n=bytes.fromhex(new)
    assert sc[off:off+len(o)]==o, (desc, sc[off:off+len(o)].hex())
    sc[off:off+len(n)]=n
    print('OK',off,desc)
data=data[:base]+bytes(sc)+data[base+len(sc):]
out=raw[:3]+bytes([raw[3]])+struct.pack('<I',8+len(data))+zlib.compress(data,9)
open(DST,'wb').write(out)
print('written',DST,len(out),hashlib.md5(out).hexdigest())
