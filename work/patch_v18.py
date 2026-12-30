"""v18（基于 v17）：
1) 点券箱/村庄宝箱 Gamble（脚本 @6321927）品质死分支修复：
   原 r12<40 → grade3；否则又判 r12<40（恒假）→ grade1；中间 grade2 永不可达。
   改第二阈值 40 → 70：40% grade3、30% grade2（[40,70)）、30% grade1。
2) 技能数值（主脚本 DoAction @6808179 内的技能定义数组）：
   dura（冷却）全部 ÷5；spCost（耗蓝）全部 ÷10，除不尽四舍五入为整数；同类型原地等长替换。
"""
import struct, zlib, hashlib, re, math
SRC='work/v17_final.swf'; DST='work/v18_final.swf'
raw=open(SRC,'rb').read(); data=zlib.decompress(raw[8:])
data=bytearray(data)

def find_tag(base_offset, want_code=None):
    p=(5+4*(data[0]>>3)+7)//8+4
    while p<len(data)-1:
        cl=struct.unpack('<H',data[p:p+2])[0]; p+=2
        code=cl>>6; ln=cl&0x3f
        if ln==0x3f: ln=struct.unpack('<I',data[p:p+4])[0]; p+=4
        bs=p; p+=ln
        if code==0: return None
        if bs==base_offset and (want_code is None or code==want_code): return code,bs,ln,body_slice(bs,ln)
def body_slice(bs,ln): return bytes(data[bs:bs+ln])

# ---- 1) Gamble 品质 ----
r=find_tag(6321927)
code,bs,ln,body=r
sc_off=bs+2; sc=bytes(data[bs+2:bs+ln])
pat=bytes.fromhex('960700040c0728000000')
hits=[m.start() for m in re.finditer(re.escape(pat), sc)]
print('gamble threshold 40 push hits',hits); assert len(hits)==2
h=hits[1]
old=int.from_bytes(sc[h+6:h+10],'little'); assert old==40
data[sc_off+h+6:sc_off+h+10]=int(70).to_bytes(4,'little')
print('Gamble 第二阈值 40 -> 70 OK @script', h)

# ---- 2) 技能 dura / spCost ----
r=find_tag(6808179,12)
code,bs,ln,body=r
m_sc_off=bs
sc=bytes(data[bs:bs+ln])

def parse_push_items(payload):
    items=[]; i=0
    while i<len(payload):
        t=payload[i]; i+=1
        if t==0:
            e=payload.index(b'\x00',i); s=payload[i:e].decode('utf-8','replace'); i=e+1; items.append(('s',s))
        elif t==7: v=struct.unpack('<i',payload[i:i+4])[0]; i+=4; items.append(('i',v))
        elif t==6: v=struct.unpack('<d',payload[i:i+8])[0]; i+=8; items.append(('d',v))
        elif t==1: v=struct.unpack('<f',payload[i:i+4])[0]; i+=4; items.append(('f',v))
        elif t==2: items.append(('n',None))
        elif t==3: items.append(('u',None))
        else: return None  # 其他类型不处理
    return items

# 遍历脚本内所有 Push 指令（用状态机正确跳过函数体之外的其它参数：用既有 Dis 无法直接拿原始位置，直接扫 0x96 并验证解析）
pos=0; dura_cnt=0; sp_cnt=0; log=[]
# 用一个线性 AVM1 扫描，处理主要带参指令以跳过操作数
def skip_action(pos):
    op=sc[pos]
    # 已知无参简单指令集合
    simple={0x00,0x04,0x05,0x06,0x07,0x08,0x09,0x0A,0x0B,0x0C,0x0D,0x0E,0x0F,0x10,0x11,0x12,0x13,0x14,0x15,0x17,0x18,0x1C,0x1D,
            0x20,0x21,0x22,0x23,0x24,0x25,0x26,0x27,0x28,0x29,0x30,0x31,0x32,0x33,0x34,0x35,0x36,0x37,0x3A,0x3B,0x3C,0x3D,0x3E,
            0x40,0x41,0x42,0x43,0x44,0x45,0x46,0x47,0x48,0x49,0x4A,0x4B,0x4C,0x4D,0x4E,0x4F,0x50,0x51,0x52,0x53,0x54,0x55,
            0x60,0x61,0x62,0x63,0x64,0x65,0x66,0x67,0x68,0x69,0x9A}
    if op in simple: return pos+1,None
    if pos+3>len(sc): return len(sc),None
    ln=struct.unpack('<H',sc[pos+1:pos+3])[0]
    return pos+3+ln, sc[pos+3:pos+3+ln]

p2=0
while p2<len(sc):
    op=sc[p2]
    nxt,pay=skip_action(p2)
    if op==0x96 and pay is not None:
        items=parse_push_items(pay)
        k=None
        if items:
            for idx,it in enumerate(items):
                if it==('s','dura'): k=idx; kind='dura'; break
                if it==('s','spCost'): k=idx; kind='spCost'
        if k is not None:
            positions=[]; i=0
            while i<len(pay):
                st=i; t=pay[i]; i+=1
                if t==0: e=pay.index(b'\x00',i); i=e+1
                elif t==7: i+=4
                elif t==6: i+=8
                elif t==1: i+=4
                positions.append((st,t))
            assert len(positions)==len(items),(kind,len(positions),len(items))
            newvals=[]
            for idx in range(k+1,len(items)-1):
                typ,v=items[idx]
                st,t=positions[idx]
                if typ=='i':
                    if kind=='dura':
                        assert v%5==0,('dura not div5',v)
                        nv=v//5
                    else:
                        nv=int(math.floor(v/10.0+0.5))
                    p_abs=p2+3+st+1
                    data[m_sc_off+p_abs:m_sc_off+p_abs+4]=struct.pack('<i',nv)
                    newvals.append(nv)
                elif typ=='d':
                    nv=0.0
                    p_abs=p2+3+st+1
                    data[m_sc_off+p_abs:m_sc_off+p_abs+8]=struct.pack('<d',nv)
                    newvals.append(nv)
                elif typ=='s':
                    newvals.append(v)
                else:
                    raise SystemExit('unexpected type %s in %s'%(typ,kind))
            if kind=='dura': dura_cnt+=1
            else: sp_cnt+=1
            log.append((kind,newvals))
    p2=nxt
print('dura arrays patched:',dura_cnt,'spCost arrays patched:',sp_cnt)
assert dura_cnt==25 and sp_cnt==25, (dura_cnt,sp_cnt)
for k,v in log:
    if k=='spCost': print('spCost',v)

out=bytes(data)
outswf=raw[:3]+bytes([raw[3]])+struct.pack('<I',8+len(out))+zlib.compress(out,9)
open(DST,'wb').write(outswf)
print('written',DST,len(outswf),'MD5',hashlib.md5(outswf).hexdigest())
