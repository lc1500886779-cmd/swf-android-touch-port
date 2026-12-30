"""v19（基于 v18）：
1) 铁匠商店装备品质（grade，即构造第 3 参数 = 新建对象时先压栈的那个值）：
   原逻辑：reg6=1；random(20)==0（5%）时 reg6=2 → 只出 普通(grade1) 95% / 蓝(grade2) 5%，无橙(grade3)。
   新逻辑（原地 59 字节重写，不改任何外部跳转目标）：
     r = random(100);  grade(reg6) = 1 + (r<3) + (r<8)
     → r<3: 3（橙 3%）; 3<=r<8: 2（蓝 5%）; r>=8: 1（普通 92%）。
2) 恢复 v17 误改的第二参数阈值（35→10），因为它不是决定颜色品质的 grade，原样恢复避免留下不明影响的改动。
"""
import struct, zlib, hashlib, re
SRC='work/v18_final.swf'; DST='work/v19_final.swf'
raw=open(SRC,'rb').read(); data=zlib.decompress(raw[8:])
p=(5+4*(data[0]>>3)+7)//8+4
while p<len(data)-1:
    cl=struct.unpack('<H',data[p:p+2])[0]; p+=2
    code=cl>>6; ln=cl&0x3f
    if ln==0x3f: ln=struct.unpack('<I',data[p:p+4])[0]; p+=4
    bs=p; body=data[p:p+ln]; p+=ln
    if code==0: break
    if code==59 and bs==6123063:
        off=bs+2; sc=bytearray(body[2:]); break
assert sc
print('old block 3349-3408:', bytes(sc[3349:3408]).hex(' '))
assert len(sc[3349:3408])==59
oldblock=bytes.fromhex(
 '9605000701000000' '87010006' '17'          # push1; storeReg6; pop  (8+4+1=13)
 '960500070f000000' '30' '8701000a' '17'      # push15; random; storeReg10; pop (8+1+4+1=14)
 '9605000714000000' '30' '12' '12' '9d02001000'  # push20;random;not;not;if->3408 (8+1+1+1+5=16)
 '96070004060701000000' '47' '87010006' '17')# push reg6,1; add2; storeReg6; pop (10+1+4+1=16)
assert bytes(sc[3349:3408])==oldblock, ('block changed', bytes(sc[3349:3408]).hex(' '))
newblock=bytes.fromhex(
 '9605000701000000'      # push 1
 '9605000764000000'      # push 100
 '30'                    # random
 '8701000a'              # storeReg 10
 '17'                    # pop
 '960200040a'            # push reg10
 '9605000703000000'      # push 3
 '48'                    # less2
 '1212'                  # not; not  (keep boolean same)
 '960200040a'            # push reg10
 '9605000708000000'      # push 8
 '48'                    # less2
 '47'                    # add2
 '47'                    # add2
 '87010006'              # storeReg 6
 '17')                   # pop
print('new block len', len(newblock))
assert len(newblock)==59
sc[3349:3408]=newblock
# 恢复 v17 阈值 35 -> 10
pat=bytes.fromhex('96070004080723000000')
hits=[m.start() for m in re.finditer(re.escape(pat), sc) if sc[m.end():m.end()+3]==bytes.fromhex('48129d')]
print('revert hits', hits); assert len(hits)==1
h=hits[0]; sc[h+6:h+10]=(10).to_bytes(4,'little')
data2=data[:off]+bytes(sc)+data[off+len(sc):]
assert len(data2)==len(data)
out=raw[:3]+bytes([raw[3]])+struct.pack('<I',8+len(data2))+zlib.compress(data2,9)
open(DST,'wb').write(out)
print('written',DST,len(out),'MD5',hashlib.md5(out).hexdigest())
