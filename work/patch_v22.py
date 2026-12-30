"""v22（基于 v21）：根治技能快捷栏在升级后丢失。
根因：Player 主脚本 saveStatusToMyData（@5540994，偏移 20076..20441）每次保存时
  先 `myData.skillSlot = []` 清空，再把 8 个 UI 元件（skillUMc/I/O/L 及 1 版）
  的 `_currentframe` 直接写回 skillSlot[0..7]。升级某技能树时该树 UI 元件帧
  重建 / 无效（0、NaN、undefined），写回就把该树槽位抹空，其他树保留。
修复（原地等长不行，本段重写并扩容脚本 tag）：
  1. 不再无条件清空：仅当 skillSlot == undefined 时初始化为 []；
  2. 每格写回改为 `frame || 原值`：AVM1 的 or(0x11) 会把 0 / NaN / undefined
     转成 false，此时取 skillSlot[i] 原值；有效帧（正整数）则照常更新。
  因此升级时未恢复的树槽位保留原值，主动拖放技能后仍能正常保存。
"""
import struct, zlib, hashlib

SRC = 'work/v21_scene.swf'
DST = 'work/v22_skill.swf'
raw = open(SRC, 'rb').read()
data = zlib.decompress(raw[8:])

# 定位 Player 脚本 tag（DoInitAction, code 59）
p = (5 + 4 * (data[0] >> 3) + 7) // 8 + 4
while p < len(data) - 1:
    hdr = p
    cl = struct.unpack('<H', data[p:p+2])[0]; p += 2
    code = cl >> 6; ln = cl & 0x3f
    if ln == 0x3f: ln = struct.unpack('<I', data[p:p+4])[0]; p += 4
    bs = p; body = data[p:p+ln]; p += ln
    if code == 0: break
    if bs == 5540994:
        tag_hdr, tag_code, tag_len = hdr, code, ln
        break
assert tag_code == 59 and bs == 5540994
sc = body[2:]  # DoInitAction: 2 字节 SpriteID 之后为 action 脚本
assert sc[20440] == 0x4F and sc[20441] == 0x96  # setMember 结束 / 下一句 push 开始
assert sc[20076] == 0x96

def preg(r): return b'\x96\x02\x00\x04' + bytes([r])
def pstr(s):
    b = s.encode('utf-8')
    return b'\x96' + struct.pack('<H', len(b)+2) + b'\x00' + b + b'\x00'
def pint(n): return b'\x96\x05\x00\x07' + struct.pack('<i', n)
GETMEM, SETMEM, INITARR, EQ, NOT, OR = 0x4E, 0x4F, 0x42, 0x49, 0x12, 0x11
UNDEF = b'\x96\x01\x00\x03'
UI_NAMES = ['skillUMc', 'skillIMc', 'skillOMc', 'skillLMc',
            'skillUMc1', 'skillIMc1', 'skillOMc1', 'skillLMc1']

def path_slot():
    # reg1.myData.skillSlot
    return preg(1) + pstr('myData') + bytes([GETMEM]) + pstr('skillSlot') + bytes([GETMEM])

new = bytearray()
# if (skillSlot == undefined) skillSlot = []
# 条件为 true（未定义）时不跳转 -> 执行初始化；已定义则跳过
cond = path_slot() + UNDEF + bytes([EQ])
new += cond
new += b'\x9D' + struct.pack('<H', 2) + struct.pack('<h', 0)  # 占位，稍后回填
if_pos = len(new) - 2
init = preg(1) + pstr('myData') + bytes([GETMEM]) + pstr('skillSlot') + pint(0) + bytes([INITARR])
init += bytes([SETMEM])
new += init
off = len(new) - (if_pos + 2)  # if 指令结束后到目标
new[if_pos:if_pos+2] = struct.pack('<h', off)

for i, name in enumerate(UI_NAMES):
    new += path_slot() + pint(i)                       # arr, i
    new += preg(2) + pstr('ui') + bytes([GETMEM]) + pstr(name) + bytes([GETMEM]) + pstr('_currentframe') + bytes([GETMEM])  # frame
    new += path_slot() + pint(i) + bytes([GETMEM])     # arr[i]
    new += bytes([OR, SETMEM])

new = bytes(new)
print('old block', 20441-20076, 'bytes -> new', len(new), 'bytes')

new_sc = sc[:20076] + new + sc[20441:]
new_body = body[:2] + new_sc
new_data = (data[:tag_hdr] + struct.pack('<H', (59 << 6) | 0x3f) + struct.pack('<I', len(new_body))
            + new_body + data[bs+tag_len:])
out = raw[:3] + bytes([raw[3]]) + struct.pack('<I', 8+len(new_data)) + zlib.compress(new_data, 9)
open(DST, 'wb').write(out)
print('written', DST, len(out), 'MD5', hashlib.md5(out).hexdigest())
