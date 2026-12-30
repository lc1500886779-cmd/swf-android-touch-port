"""v23（基于 v21）：根治技能快捷栏升级后丢失（不改变脚本中段长度，避免跳转错位）。
Player 脚本 @5540994 的 saveStatusToMyData 中 skillSlot 段（20076..20441，365B）：
  原逻辑：myData.skillSlot = [] 后，把 8 个 UI 元件的 _currentframe 直接写回。
  升级某技能树时该树 UI 元件帧重建为无效值，写回就把该树槽位抹空。
修复：
  1. 20076..20441 原地替换为等长 365 字节：调用 `_global.__fixSkillSlot(reg1, reg2)`
     后 jump 回 20441（其余字节填充为不可达的 jump/pop，保持字符串与后续跳转地址不变）。
  2. 在 Player 脚本末尾追加 `_global.__fixSkillSlot` 函数：
     仅当 skillSlot 未定义时才初始化为 []；对每格仅在帧为真值（非 0/NaN/undefined）
     时才覆盖，否则保留原值。等价于：升级后未恢复的槽位保留原技能。
"""
import struct, zlib, hashlib

SRC = 'work/v21_scene.swf'
DST = 'work/v23_skill.swf'
raw = open(SRC, 'rb').read()
data = zlib.decompress(raw[8:])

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
sc = body[2:]
assert sc[-1] == 0x00 and sc[20440] == 0x4F and sc[20441] == 0x96
assert sc[20076] == 0x96 and (20441 - 20076) == 365

GETVAR, GETMEM, SETMEM, CALL, POP = 0x1C, 0x4E, 0x4F, 0x52, 0x17
EQ, NOT, DUP, IF, JUMP, INITARR, UNDEF = 0x49, 0x12, 0x4C, 0x9D, 0x99, 0x42, b'\x96\x01\x00\x03'

def preg(r): return b'\x96\x02\x00\x04' + bytes([r])
def pstr(s):
    b = s.encode('utf-8')
    return b'\x96' + struct.pack('<H', len(b)+2) + b'\x00' + b + b'\x00'
def pint(n): return b'\x96\x05\x00\x07' + struct.pack('<i', n)

UI_NAMES = ['skillUMc','skillIMc','skillOMc','skillLMc',
            'skillUMc1','skillIMc1','skillOMc1','skillLMc1']

# ---- 1) 等长块：call _global.__fixSkillSlot(reg1, reg2); jump 20441 ----
call = (preg(1) + preg(2) + pint(2)
        + pstr('_global') + bytes([GETVAR]) + pstr('__fixSkillSlot') + bytes([GETMEM])
        + bytes([CALL, POP]))
assert len(call) == 53
block = bytearray(call)
block += bytes([JUMP, 0x02, 0x00]) + struct.pack('<h', 20441 - (20076 + len(call) + 5))
block += bytes([POP]) * (365 - len(block))
assert len(block) == 365

# ---- 2) 末尾追加 __fixSkillSlot 函数 ----
items = []
def emit(x): items.append(x)
def label(n): items.append(('label', n))
def iff(n): items.append(('if', n))
def jmp(n): items.append(('jump', n))

def md():      return preg(3) + pstr('myData') + bytes([GETMEM])
def slot():    return md() + pstr('skillSlot') + bytes([GETMEM])
def frame(name): return preg(4) + pstr('ui') + bytes([GETMEM]) + pstr(name) + bytes([GETMEM]) + pstr('_currentframe') + bytes([GETMEM])

# 若未定义则初始化
emit(slot() + UNDEF + bytes([EQ, NOT]))
iff('INIT_DONE')
emit(md() + pstr('skillSlot') + pint(0) + bytes([INITARR]))
emit(bytes([SETMEM]))
label('INIT_DONE')

for i, name in enumerate(UI_NAMES):
    emit(slot() + pint(i))            # [arr, i]
    emit(frame(name))                 # [arr, i, f]
    emit(bytes([DUP, NOT]))           # [arr, i, f, !f]
    iff('SKIP%d' % i)
    emit(bytes([SETMEM]))
    jmp('NEXT%d' % i)
    label('SKIP%d' % i)
    emit(bytes([POP]) * 3)
    label('NEXT%d' % i)

emit(b'\x00')  # function end

# 汇编跳转（绝对偏移，本函数里的目标都在追加段内）
pos = 0; labels = {}
for it in items:
    if isinstance(it, bytes): pos += len(it)
    elif it[0] == 'label': labels[it[1]] = pos
    else: pos += 5
body_fn = bytearray(); pos = 0
for it in items:
    if isinstance(it, bytes): body_fn += it; pos += len(it)
    elif it[0] == 'label': continue
    else:
        kind, name = it
        off = labels[name] - (pos + 5)
        body_fn += bytes([IF if kind == 'if' else JUMP, 0x02, 0x00]) + struct.pack('<h', off)
        pos += 5
body_fn = bytes(body_fn)

meta = (b'__fixSkillSlot\x00' + struct.pack('<H', 2) + bytes([0]) + struct.pack('<H', 0)
        + bytes([3]) + b'a\x00' + bytes([4]) + b'b\x00')
define_fn = bytes([0x8E]) + struct.pack('<H', len(meta)) + meta + struct.pack('<H', len(body_fn)) + body_fn

append = (pstr('_global') + bytes([GETVAR]) + pstr('__fixSkillSlot') + define_fn + bytes([SETMEM]))

new_sc = sc[:20076] + bytes(block) + sc[20441:-1] + append + b'\x00'
new_body = body[:2] + new_sc
new_data = (data[:tag_hdr] + struct.pack('<H', (59 << 6) | 0x3f) + struct.pack('<I', len(new_body))
            + new_body + data[bs+tag_len:])
out = raw[:3] + bytes([raw[3]]) + struct.pack('<I', 8 + len(new_data)) + zlib.compress(new_data, 9)
open(DST, 'wb').write(out)
print('block 365B, call', len(call), 'append', len(append), 'fn body', len(body_fn), 'script', len(sc), '->', len(new_sc))
print('written', DST, len(out), 'MD5', hashlib.md5(out).hexdigest())
