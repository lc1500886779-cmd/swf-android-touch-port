"""v6 最终补丁（在 patch_mochi 产物之上）：
1. 灯道具免金币：判定侧 150→0、扣钱侧 150→0（金币不足判定恒假 + 扣 0 金币）
2. mE 灯出货率 15%→100%；mEII 灯 50%→100%（mEI 本来就是 100%，不动）
3. 付费宝箱（chestMochiCoins）必刷：两处创建判断 `newItems.length>0` 的
   `if +22` 改成 `if +0` —— 判断照样执行、栈平衡不变，但任何情况都落到
   「箱子不存在就创建」，等于每次进图必刷免费付费箱。

每处都先校验原始字节，不匹配立即中止，不写半成品。
"""
import struct
import zlib
import sys

SRC = 'work/v6_base.swf'
DST = 'work/v11_final.swf'

# (脚本特征, 脚本内偏移, 期望原始字节, 新字节, 说明)
PATCHES = [
    (b'\xb2\xe2\xc7\xae'.decode('utf-8') if False else 'ME没钱',
     3512, bytes.fromhex('9605000796000000'), bytes.fromhex('9605000700000000'),
     '灯判定: 等级*150 -> 等级*0'),
    ('ME没钱', 3603, bytes.fromhex('9605000796000000'), bytes.fromhex('9605000700000000'),
     '灯扣钱: money-150 -> money-0'),
    ('ME没钱', 3623, bytes.fromhex('960500070f000000'), bytes.fromhex('9605000764000000'),
     'mE 出货率 15% -> 100%'),
    ('ME没钱', 4142, bytes.fromhex('9605000732000000'), bytes.fromhex('9605000764000000'),
     'mEII 出货率 50% -> 100%'),
    ('@pointAndHintCoins+chestMochiCoins@DoInit', 15341,
     bytes.fromhex('9d02001600'), bytes.fromhex('9d02000000'),
     '付费箱创建点A: length>0 判断 if+22 -> if+0'),
    ('@DoAction+chestMochiCoins', 4746,
     bytes.fromhex('9d02001600'), bytes.fromhex('9d02000000'),
     '付费箱创建点B: length>0 判断 if+22 -> if+0'),
    # --- 2026-11-24 二版：箱子产出均衡 v2（戒指回归 + 第13类杂货 + 水晶配比） ---
    # 12面骰 -> 13面骰：多出的 reg4==12 档专走杂货，戒指类完整保留
    ('@Chest@randomItem', 11970,
     bytes.fromhex('960500070c000000'), bytes.fromhex('960500070d000000'),
     'random(12) -> random(13)：新增第13档走杂货（约7.7%）'),
    # Ring 判定 11 -> 12：戒指挪到第13档判定上，原第11档（约7.7%）落杂货
    ('@Chest@randomItem', 15586,
     bytes.fromhex('9607000404070b000000'), bytes.fromhex('9607000404070c000000'),
     'Ring 判定 reg4==11 -> reg4==12'),
    # Ring 生成后跳 return 改为落杂货段（reg4==11 时）
    ('@Chest@randomItem', 15708,
     bytes.fromhex('9902007603'), bytes.fromhex('9902000000'),
     'Ring分支收尾 jump+886 -> jump+0：reg4==11 落入杂货段'),
    # 杂货内部重排（reg10=random(100)）：药水15 / 四色水晶36 / 传送16 / 书16 / 宝石17
    ('@Chest@randomItem', 15713,
     bytes.fromhex('960700040a073c000000'), bytes.fromhex('960700040a070f000000'),
     '杂货内药水阈值 60 -> 15（药水占比 15%）'),
    ('@Chest@randomItem', 16046,
     bytes.fromhex('960700040a0755000000'), bytes.fromhex('960700040a0733000000'),
     '杂货内水晶入口 85 -> 51（四色水晶 36%）'),
    ('@Chest@randomItem', 16328,
     bytes.fromhex('960700040a075a000000'), bytes.fromhex('960700040a0743000000'),
     '杂货内传送阈值 90 -> 67（传送 16%）'),
    ('@Chest@randomItem', 16370,
     bytes.fromhex('960700040a075f000000'), bytes.fromhex('960700040a0753000000'),
     '杂货内书阈值 95 -> 83（书 16%，宝石 17%）'),
    # --- 2026-11-24 三版：负重放宽（用户定：力量*15，基数 80 不变） ---
    # 原公式 encumbrance0 = strength*5 + 80；改后 strength*15 + 80
    # 字节模式 96 05 00 07 <int32 LE> 与灯补丁同源，已实机验证过
    ('@Player@encumbrance', 10414,
     bytes.fromhex('9605000705000000'), bytes.fromhex('960500070f000000'),
     '负重公式: 力量*5 -> 力量*15（加力量路径）'),
    ('@Player@encumbrance', 15904,
     bytes.fromhex('9605000705000000'), bytes.fromhex('960500070f000000'),
     '负重公式: 力量*5 -> 力量*15（重算路径）'),
    # --- 2026-11-24 四版：掉箱率 20% -> 10%（用户定），灯出货率保持 100% ---
    ('@blockCount@dropRate', 5303,
     bytes.fromhex('9605000750000000'), bytes.fromhex('960500075a000000'),
     '掉箱判定阈值 80 -> 90（Greater 语义 r>90 = 10% 掉箱）'),
]


def decompress(raw):
    if raw[:3] == b'CWS':
        return zlib.decompress(raw[8:])
    if raw[:3] == b'ZWS':
        import lzma
        return lzma.decompress(raw[12:])
    return raw[8:]


def header_end(data):
    nbits = data[0] >> 3
    return (5 + 4 * nbits + 7) // 8 + 4


def find_script(data, mark_kind):
    """按特征找唯一目标脚本。mark_kind:
       'ME没钱' -> DoInitAction 且含 'ME没钱'
       '@pointAndHintCoins+chestMochiCoins@DoInit' -> DoInitAction 同时含两者
       '@DoAction+chestMochiCoins' -> DoAction 含 chestMochiCoins
    """
    pos = header_end(data)
    found = []
    while pos < len(data) - 1:
        code_len = struct.unpack('<H', data[pos:pos + 2])[0]
        pos += 2
        code = code_len >> 6
        ln = code_len & 0x3f
        if ln == 0x3f:
            ln = struct.unpack('<I', data[pos:pos + 4])[0]
            pos += 4
        body_start = pos
        pos += ln
        if code == 0:
            break
        if code in (12, 59):
            script = data[body_start + (2 if code == 59 else 0):body_start + ln]
            if mark_kind == 'ME没钱' and code == 59 and 'ME没钱'.encode() in script:
                found.append((body_start, script))
            elif mark_kind == '@Chest@randomItem':
                if code == 59 and b'randomItem' in script[:4000]:
                    found.append((body_start, script))
            elif mark_kind == '@Player@encumbrance':
                if (code == 59 and b'encumbrance0' in script
                        and len(script) > 100000):
                    found.append((body_start, script))
            elif mark_kind == '@blockCount@dropRate':
                if (code == 59 and b'dropRate' in script[:3000]
                        and len(script) == 22462):
                    found.append((body_start, script))
            elif mark_kind.startswith('@pointAndHintCoins'):
                if (code == 59 and b'pointAndHintCoins' in script
                        and b'chestMochiCoins' in script):
                    found.append((body_start, script))
            elif mark_kind.startswith('@DoAction+chestMochiCoins'):
                if code == 12 and b'chestMochiCoins' in script:
                    found.append((body_start, script))
    return found


def main():
    raw = open(SRC, 'rb').read()
    data = decompress(raw)
    magic, version = raw[:3], raw[3]
    applied = []
    for mark, off, old, new, desc in PATCHES:
        cands = find_script(data, mark)
        if len(cands) != 1:
            raise SystemExit('特征 %r 命中 %d 个脚本（需唯一），中止' % (mark, len(cands)))
        body_start, script = cands[0]
        if script[off:off + len(old)] != old:
            raise SystemExit('校验失败 %s @%d: %s（期望 %s），中止'
                             % (desc, off, script[off:off + len(old)].hex(), old.hex()))
        abs_at = body_start + (2 if mark != '@DoAction+chestMochiCoins' else 0) + off
        data = data[:abs_at] + new + data[abs_at + len(old):]
        applied.append('%s @script+%d' % (desc, off))
    for a in applied:
        print('OK:', a)
    out = magic + bytes([version]) + struct.pack('<I', 8 + len(data)) + zlib.compress(data, 9)
    open(DST, 'wb').write(out)
    import hashlib
    print('已写出:', DST, '%.1fMB' % (len(out) / 1048576),
          'MD5', hashlib.md5(open(DST, 'rb').read()).hexdigest())


if __name__ == '__main__':
    main()
