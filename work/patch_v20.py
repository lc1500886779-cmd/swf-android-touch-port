"""v20（基于 v19）：技能蓝耗二次平衡。
用户确认：
  1) 绝对蓝耗 >20 的：本来很高（最高档 >=30，大招级）-> 22/20/18（约 20）；
     其余（21..26）-> 12/11/10（约 10）。
  2) 百分比蓝耗 4 个技能（原 9~10%）-> 8/7/6%，落在用户说的 5~8 个点。
按技能 id 10..34 顺序定位 spCost 数组，原地等长替换 4 字节 int32，不改任何跳转。
"""
import struct, zlib, hashlib

SRC = 'work/v19_final.swf'
DST = 'work/v20_final.swf'
raw = open(SRC, 'rb').read()
data = bytearray(zlib.decompress(raw[8:]))

# 目标：技能 id -> 新的三档蓝耗
PLAN = {
    14: (12, 11, 10),
    16: (12, 11, 10),
    17: (22, 20, 18),   # 原 30/26/23，高蓝耗大招 -> 20 左右
    20: (12, 11, 10),
    21: (22, 20, 18),   # 原 130/100/70，高蓝耗大招 -> 20 左右
    24: (12, 11, 10),
    25: (22, 20, 18),   # 原 80/75/70，高蓝耗大招 -> 20 左右
    26: (22, 20, 18),   # 原 40/30/20，高蓝耗大招 -> 20 左右
    27: (12, 11, 10),
    32: (12, 11, 10),
    # 百分比蓝耗技能 -> 5~8 个点
    15: (8, 7, 6),
    18: (8, 7, 6),
    33: (8, 7, 6),
    34: (8, 7, 6),
}

# 定位主脚本 DoAction @6808179
p = (5 + 4 * (data[0] >> 3) + 7) // 8 + 4
while p < len(data) - 1:
    cl = struct.unpack('<H', data[p:p+2])[0]; p += 2
    code = cl >> 6; ln = cl & 0x3f
    if ln == 0x3f: ln = struct.unpack('<I', data[p:p+4])[0]; p += 4
    bs = p; body = bytes(data[p:p+ln]); p += ln
    if code == 0: break
    if code == 12 and bs == 6808179:
        sc_off = bs; sc = body; break
assert sc is not None

SIMPLE = {0x00,0x04,0x05,0x06,0x07,0x08,0x09,0x0A,0x0B,0x0C,0x0D,0x0E,0x0F,0x10,0x11,0x12,0x13,0x14,0x15,0x17,0x18,
    0x1C,0x1D,0x20,0x21,0x22,0x23,0x24,0x25,0x26,0x27,0x28,0x29,0x30,0x31,0x32,0x33,0x34,0x35,0x36,0x37,0x3A,0x3B,0x3C,
    0x3D,0x3E,0x40,0x41,0x42,0x43,0x44,0x45,0x46,0x47,0x48,0x49,0x4A,0x4B,0x4C,0x4D,0x4E,0x4F,0x50,0x51,0x52,0x53,0x54,0x55,
    0x60,0x61,0x62,0x63,0x64,0x65,0x66,0x67,0x68,0x69,0x9A}

def parse_payload(pay):
    """返回 [(type, value, byte_offset)]，byte_offset 为类型字节在 pay 中的位置。"""
    items = []; i = 0
    while i < len(pay):
        st = i; t = pay[i]; i += 1
        if t == 0:
            e = pay.index(b'\x00', i); items.append(('s', pay[i:e].decode('utf-8','replace'), st)); i = e + 1
        elif t == 7: items.append(('i', struct.unpack('<i', pay[i:i+4])[0], st)); i += 4
        elif t == 6: items.append(('d', struct.unpack('<d', pay[i:i+8])[0], st)); i += 8
        elif t == 1: items.append(('f', struct.unpack('<f', pay[i:i+4])[0], st)); i += 4
        elif t == 2: items.append(('n', None, st))
        elif t == 3: items.append(('u', None, st))
        else: return None
    return items

q = 0; sid = 10; patched = []
while q < len(sc):
    op = sc[q]
    if op in SIMPLE: q += 1; continue
    ln2 = struct.unpack('<H', sc[q+1:q+3])[0]
    pay = sc[q+3:q+3+ln2]; q += 3 + ln2
    if op != 0x96: continue
    items = parse_payload(pay)
    if not items: continue
    for k, (t, v, st) in enumerate(items):
        if (t, v) == ('s', 'spCost'):
            # 取 spCost 后前 3 个 int；绝对蓝耗后面还有 count=4，百分比蓝耗后面是 "%" + count=4
            nums = []
            pct = False
            for it in items[k+1:]:
                if it[0] == 'i':
                    if len(nums) == 3:
                        assert it[1] == 4, (sid, it)  # 数组元素个数
                        break
                    nums.append(it)
                elif it[0] == 's' and it[1] == '%':
                    pct = True
                    break
                else:
                    break
            assert len(nums) == 3, (sid, nums)
            if sid in PLAN:
                newvals = PLAN[sid]
                oldvals = [it[1] for it in nums]
                if pct:
                    assert max(oldvals) <= 10, (sid, oldvals)
                else:
                    assert max(oldvals) > 20, (sid, oldvals)
                for it, nv in zip(nums, newvals):
                    abs_pos = sc_off + q - ln2 + it[2] + 1  # 当前 push 起点 = q-3-ln2；pay 起点 = +3；值起点 = +st+1
                    assert data[abs_pos:abs_pos+4] == struct.pack('<i', it[1]), (sid, abs_pos)
                    data[abs_pos:abs_pos+4] = struct.pack('<i', nv)
                patched.append((sid, oldvals, newvals))
            sid += 1
            break

assert sid == 35, ('spCost 组数异常', sid)
assert len(patched) == len(PLAN)
for sid_, old, new in patched:
    print('skill %2d: %-18s -> %s' % (sid_, old, new))

out = raw[:3] + bytes([raw[3]]) + struct.pack('<I', 8 + len(data)) + zlib.compress(bytes(data), 9)
open(DST, 'wb').write(out)
print('written', DST, len(out), 'MD5', hashlib.md5(out).hexdigest())
