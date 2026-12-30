"""把箱子的产出改成「抽奖箱」那一套概率，并修正掉箱率。

依据（静态核对，见项目档案）：
  AVM1: 0x47 = Add2，0x48 = Less2，0x49 = Equals2
  抽奖箱（脚本104）的档位写法 = Less2 + 20/40/60/80，else 为最低档。

改动（全部等长，不动任何跳转结构）：
  1) Enemy 掉落判定：push 5 → push 80
     原式 !(random(100) < 5) 是 95%，改成 !(r < 80) 即 20%
  2) Chest.randomItem 11619：If(0x9D) → Jump(0x99)
     让「普通箱子」也走 5 档分支（A 分支只有 3 个档位槽，做不到 5 档）
  3) 5 档分支阈值 1/3/6/10 → 20/40/60/80，档位 4/3/2/1/0 → 5/4/3/2/1
     结果与抽奖箱一致：每档 20%
"""
import struct
import zlib

SRC = 'backup/arcuz2_cn.orig.swf'
DST = 'work/v5_lottery.swf'


def header_end(x):
    n = x[0] >> 3
    return (5 + 4 * n + 7) // 8 + 4


def iter_tags(d):
    pos = header_end(d)
    total = len(d)
    while pos < total - 1:
        cl = struct.unpack('<H', d[pos:pos + 2])[0]
        pos += 2
        code = cl >> 6
        ln = cl & 0x3f
        if ln == 0x3f:
            ln = struct.unpack('<I', d[pos:pos + 4])[0]
            pos += 4
        yield code, pos, ln
        pos += ln
        if code == 0:
            return


def find_script(d, *markers):
    for code, off, ln in iter_tags(d):
        if code not in (12, 59):
            continue
        body = d[off:off + ln]
        sc = body[2:] if code == 59 else body
        if all(m in sc for m in markers):
            return code, off, ln, sc
    raise SystemExit('没找到脚本: %r' % (markers,))


def apply_edits(script, edits, name):
    for rel, expect, new in edits:
        old = bytes.fromhex(expect)
        rep = bytes.fromhex(new)
        assert len(old) == len(rep), '%s 偏移%d 替换必须等长' % (name, rel)
        actual = script[rel:rel + len(old)]
        assert actual == old, '%s 偏移%d 字节不符\n  期望 %s\n  实际 %s' % (
            name, rel, old.hex(), actual.hex())
        script = script[:rel] + rep + script[rel + len(old):]
    return script


def main():
    raw = open(SRC, 'rb').read()
    d = zlib.decompress(raw[8:])

    # ---------- 1) 掉箱判定 95% → 20% ----------
    code, off, ln, sc = find_script(d, b'blockCount')
    base = off + (2 if code == 59 else 0)
    sc = apply_edits(sc, [(5303, '9605000705000000', '9605000750000000')], 'Enemy.drop')
    d = d[:base] + sc + d[base + len(sc):]
    print('[1] 掉箱：!(random(100) < 80) → 20%')

    # ---------- 2)(3) Chest.randomItem ----------
    code, off, ln, sc = find_script(d, b'randomItem', '普通箱子'.encode())
    base = off + (2 if code == 59 else 0)
    edits = [
        (11617, '49', '48'),                        # Equals2 → Less2：普通箱子也走 5 档分支
                                                    # （不能改成 Jump：If 会弹栈、Jump 不会）
        (11722, '01000000', '14000000'),            # 阈值 1  → 20
        (11737, '04000000', '05000000'),            # 档位 4  → 5
        (11757, '03000000', '28000000'),            # 阈值 3  → 40
        (11772, '03000000', '04000000'),            # 档位 3  → 4
        (11792, '06000000', '3c000000'),            # 阈值 6  → 60
        (11807, '02000000', '03000000'),            # 档位 2  → 3
        (11827, '0a000000', '50000000'),            # 阈值 10 → 80
        (11842, '01000000', '02000000'),            # 档位 1  → 2
        (11860, '0000000000000000', '000000000000f03f'),  # 末档 double 0.0 → 1.0
    ]
    sc = apply_edits(sc, edits, 'Chest.randomItem')
    d = d[:base] + sc + d[base + len(sc):]
    print('[2] 普通箱子改走 5 档分支，阈值 20/40/60/80，档位 5/4/3/2/1')

    out = raw[:3] + bytes([raw[3]]) + struct.pack('<I', 8 + len(d)) + zlib.compress(d, 9)
    open(DST, 'wb').write(out)
    print('已写出 %s  %.1fMB  FileLength=%d（应为 %d）'
          % (DST, len(out) / 1048576, struct.unpack('<I', out[4:8])[0], 8 + len(d)))


if __name__ == '__main__':
    main()
