"""v16：神灯出箱品质改成「交给 init2 自己的随机品质逻辑」。
v15 用 `push 0; push 4; random; add2` 算 0..3 传进 init2(level, q)，实机却只出普通箱子。
v16 把 q 改成 undefined：init2 内部本来就有 `if (quality === undefined) quality = random(4)` 的原生分支
  （@5151 函数内 5425: push 4; random; storeReg 5），四条路径全部走游戏自己写的随机逻辑。
等长替换：15 字节 → push undefined; push null; pop; push false; pop（净效果：栈顶为 undefined）。
"""
import struct, zlib, hashlib, re
SRC='work/v15_final.swf'; DST='work/v16_final.swf'
raw=open(SRC,'rb').read(); data=zlib.decompress(raw[8:])
p=(5+4*(data[0]>>3)+7)//8+4
while p<len(data)-1:
    cl=struct.unpack('<H',data[p:p+2])[0]; p+=2
    code=cl>>6; ln=cl&0x3f
    if ln==0x3f: ln=struct.unpack('<I',data[p:p+4])[0]; p+=4
    bs=p; body=data[p:p+ln]; p+=ln
    if code==0: break
    if code==59 and bs==5682357:
        sc_off=bs+2; sc=body[2:]; break
assert sc
old=bytes.fromhex('960a00070000000007040000003047')
# push undefined (96 01 00 03) | push null; pop (96 01 00 02 17) | push false; pop (96 02 00 05 00 17)
new=bytes.fromhex('96010003'+'9601000217'+'960200050017')
assert len(new)==len(old)==15
hits=[m.start() for m in re.finditer(re.escape(old), sc)]
print('hits',hits,'count',len(hits)); assert len(hits)==2
sc2=bytearray(sc)
for h in hits: sc2[h:h+15]=new
data2=data[:sc_off]+bytes(sc2)+data[sc_off+len(sc):]
assert len(data2)==len(data)
out=raw[:3]+bytes([raw[3]])+struct.pack('<I',8+len(data2))+zlib.compress(data2,9)
open(DST,'wb').write(out)
print('written',DST,len(out),'MD5',hashlib.md5(out).hexdigest())
