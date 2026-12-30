"""按 ConstantPool 原始顺序输出，看某个关键词所在的池子里都定义了什么。
去重后的字符串列表会丢上下文，这里保留每个池子的完整内容。
"""
import struct
import zlib
import sys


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


def dec(b):
    for enc in ('utf-8', 'gbk'):
        try:
            return b.decode(enc)
        except Exception:
            pass
    return b.decode('latin1')


def pools_of_actions(body, pools):
    i, n = 0, len(body)
    while i < n:
        ac = body[i]
        i += 1
        if ac == 0:
            break
        if ac >= 0x80:
            if i + 2 > n:
                break
            ln = struct.unpack('<H', body[i:i + 2])[0]
            i += 2
            arg = body[i:i + ln]
            i += ln
            if ac == 0x88 and len(arg) >= 2:
                cnt = struct.unpack('<H', arg[0:2])[0]
                items = [dec(b) for b in arg[2:].split(b'\x00')[:cnt]]
                if items:
                    pools.append(items)


def main(path):
    raw = open(path, 'rb').read()
    data = decompress(raw)
    pos = header_end(data)
    pools = []
    while pos < len(data) - 1:
        code_len = struct.unpack('<H', data[pos:pos + 2])[0]
        pos += 2
        code = code_len >> 6
        ln = code_len & 0x3f
        if ln == 0x3f:
            if pos + 4 > len(data):
                break
            ln = struct.unpack('<I', data[pos:pos + 4])[0]
            pos += 4
        body = data[pos:pos + ln]
        if code == 12:
            pools_of_actions(body, pools)
        elif code == 59:
            pools_of_actions(body[2:], pools)
        pos += ln
        if code == 0:
            break
    return pools


if __name__ == '__main__':
    pools = main(sys.argv[1])
    target = sys.argv[2] if len(sys.argv) > 2 else 'CrystalPack'
    print('常量池总数:', len(pools))
    shown = 0
    for idx, items in enumerate(pools):
        if any(target in x for x in items):
            print('\n===== 池 #%d（%d 项）=====' % (idx, len(items)))
            for x in items:
                if x.strip():
                    print('   ', x[:90])
            shown += 1
            if shown >= 3:
                break
    if not shown:
        print('没有包含 %s 的池' % target)
