"""按字节偏移做等长替换的通用补丁工具。
只替换等长内容，不动 tag 长度，不重算跳转，风险最低。
"""
import struct
import zlib
import sys


def decompress(raw):
    if raw[:3] == b'CWS':
        return zlib.decompress(raw[8:]), 'CWS'
    if raw[:3] == b'ZWS':
        import lzma
        return lzma.decompress(raw[12:]), 'ZWS'
    return raw[8:], 'FWS'


def header_end(data):
    nbits = data[0] >> 3
    return (5 + 4 * nbits + 7) // 8 + 4


def push_int(v):
    payload = bytes([7]) + struct.pack('<i', v)
    return b'\x96' + struct.pack('<H', len(payload)) + payload


def iter_tags(data):
    """产出 (tag_code, body_offset, body_length)"""
    pos = header_end(data)
    total = len(data)
    while pos < total - 1:
        code_len = struct.unpack('<H', data[pos:pos + 2])[0]
        pos += 2
        code = code_len >> 6
        ln = code_len & 0x3f
        if ln == 0x3f:
            if pos + 4 > total:
                break
            ln = struct.unpack('<I', data[pos:pos + 4])[0]
            pos += 4
        yield code, pos, ln
        pos += ln
        if code == 0:
            break


def find_script(data, marker, skip=0):
    """找包含 marker 字符串的 DoInitAction / DoAction，返回 (脚本绝对起点的偏移, 脚本字节)"""
    found = 0
    for code, off, ln in iter_tags(data):
        if code not in (12, 59):
            continue
        body = data[off:off + ln]
        script = body[2:] if code == 59 else body
        script_abs = off + (2 if code == 59 else 0)
        if marker.encode() in script:
            if found == skip:
                return script_abs, script
            found += 1
    return None, None


def patch_bytes(src, dst, marker, edits):
    """edits: [(相对脚本偏移, 期望原字节 hex, 新字节 hex)]"""
    raw = open(src, 'rb').read()
    data, sig = decompress(raw)
    magic = raw[:3]
    version = raw[3]

    script_abs, script = find_script(data, marker)
    if script_abs is None:
        raise SystemExit('没找到包含 %s 的脚本' % marker)

    for rel, expect_hex, new_hex in edits:
        old = bytes.fromhex(expect_hex)
        new = bytes.fromhex(new_hex)
        assert len(old) == len(new), '替换必须等长'
        actual = data[script_abs + rel: script_abs + rel + len(old)]
        if actual != old:
            raise SystemExit('偏移 %d 处字节不符\n期望 %s\n实际 %s' % (rel, old.hex(), actual.hex()))
        data = data[:script_abs + rel] + new + data[script_abs + rel + len(old):]
        print('已替换 偏移 %d: %s -> %s' % (rel, old.hex(), new.hex()))

    # 头部 FileLength = 解压后总长度（含 8 字节头），不是压缩后大小
    new_body = zlib.compress(data, 9) if sig == 'CWS' else data
    out = magic + bytes([version]) + struct.pack('<I', 8 + len(data)) + new_body
    open(dst, 'wb').write(out)
    print('已写出:', dst, '%.1fMB' % (len(out) / 1048576))


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('src')
    ap.add_argument('dst')
    ap.add_argument('marker')
    ap.add_argument('rel', type=int)
    ap.add_argument('expect')
    ap.add_argument('new')
    a = ap.parse_args()
    patch_bytes(a.src, a.dst, a.marker, [(a.rel, a.expect, a.new)])
