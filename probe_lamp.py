"""只读探查：定位 'ME没钱' 所在脚本并反汇编其附近的判定逻辑。
不修改任何文件。坐标系：解压后 body（含头，tag 遍历从 header_end 起）。
"""
import struct
import zlib
import sys

sys.path.insert(0, '.')
from disasm import disasm, parse_push, header_end, NAMES

PATH = 'work/v5_lottery.swf'
TARGET_RAW = 5682980          # 'ME没钱' 在 raw（含8字节头）里的偏移
NEEDLES = ['ME没钱', 'ME成功', 'ME失败', 'Gamble', 'gamble', 'coins']


def load():
    """返回不含 8 字节 SWF 头的解压体，与 disasm.py 坐标系一致。"""
    raw = open(PATH, 'rb').read()
    if raw[:3] == b'CWS':
        return zlib.decompress(raw[8:])
    return raw[8:]


def walk_tags(data, pos, end, depth, hits, sprite_stack=()):
    """递归遍历 tag 树，记录 DoAction/DoInitAction。"""
    while pos < end - 1:
        code_len = struct.unpack('<H', data[pos:pos + 2])[0]
        pos += 2
        code = code_len >> 6
        ln = code_len & 0x3f
        if ln == 0x3f:
            ln = struct.unpack('<I', data[pos:pos + 4])[0]
            pos += 4
        body_start = pos
        body = data[pos:pos + ln]
        pos += ln
        if code == 0:
            return
        if code == 12 or code == 59:
            script = body[2:] if code == 59 else body
            hits.append({'kind': 'DoInitAction' if code == 59 else 'DoAction',
                         'abs': body_start, 'end': body_start + ln,
                         'sprite': sprite_stack, 'script': script})
        elif code == 39 and depth < 8:   # DefineSprite
            sid = struct.unpack('<H', body[:2])[0]
            inner = body[6:]             # spriteId(2) + frameCount(2) + reserved(2)
            walk_tags(data, body_start + 6, body_start + ln, depth + 1,
                      hits, sprite_stack + (sid,))


def collect_pool(script):
    """脚本开头的 ConstantPool（可能不唯一，取所有）。返回 (pools, first_pool)。"""
    pools = []
    j, m = 0, len(script)
    while j < m:
        ac = script[j]
        j += 1
        if ac == 0:
            break
        if ac < 0x80:
            continue
        if j + 2 > m:
            break
        l = struct.unpack('<H', script[j:j + 2])[0]
        a = script[j:j + l]
        j += l
        if ac == 0x88 and len(a) >= 2:
            cnt = struct.unpack('<H', a[:2])[0]
            body = a[2:]
            items, i = [], 0
            ok = True
            for _ in range(cnt):
                e = body.find(b'\x00', i)
                if e < 0:
                    ok = False
                    break
                items.append(body[i:e].decode('utf-8', 'replace'))
                i = e + 1
            if ok:
                pools.append(items)
    return pools


def find_scripts():
    data = load()
    hits = []
    walk_tags(data, header_end(data), len(data), 0, hits)
    return data, hits


def disasm_script(script, pool, needle_bytes, ctx_before=25, ctx_after=45):
    """反汇编整个脚本，返回行列表；pool 取第一个常量池（近似）。"""
    p = pool[0] if pool else []
    lines = disasm(script, p)
    out = []
    for idx, ln in enumerate(lines):
        if needle_bytes.decode('utf-8') in ln or any(n in ln for n in NEEDLES):
            lo = max(0, idx - ctx_before)
            hi = min(len(lines), idx + ctx_after)
            out.append(('---- hit @%s ----' % ln.split()[0],
                        [l[7:] for l in lines[lo:hi]]))
    return lines, out


def main():
    data, hits = find_scripts()
    target = TARGET_RAW - 8  # 转成 data 坐标
    print('target offset in decompressed body:', target)
    owner = None
    for h in hits:
        # tag body 起点略早于脚本内容，用 tag 覆盖范围判断
        if h['abs'] - 8 <= target <= h['end'] - 8:
            owner = h
    print('total action tags:', len(hits))
    if owner is None:
        # 找最近的
        best = min(hits, key=lambda h: abs(h['abs'] - 8 - target))
        owner = best
        print('no exact owner, nearest at', best['abs'])
    print('owner:', owner['kind'], 'abs=%d' % owner['abs'],
          'sprites=', owner['sprite'])
    script = owner['script']
    pools = collect_pool(script)
    print('pool count:', len(pools), 'first pool size:',
          len(pools[0]) if pools else 0)
    if pools:
        p0 = pools[0]
        for i, s in enumerate(p0):
            if any(n in s for n in NEEDLES):
                print('  pool[%d] = %r' % (i, s))
    lines, snippets = disasm_script(script, pools, 'ME没钱'.encode())
    print('script bytes:', len(script), 'lines:', len(lines))
    for tag, seg in snippets:
        print(tag)
        for l in seg:
            print('   ', l)


if __name__ == '__main__':
    main()
