"""把付费宝箱的取件来源从「服务器下发的 newItems」改成「本地固定的 Gamble 抽奖指令」。

原理：
原代码   arr = reg2.mochiCoinsSaveData.newItems[0].split("-", 1)
改后     arr = "Gamble-".split("-", 1)

长度刚好都是 40 字节，用 push 0.0 / pop 补齐，所以不需要重算任何跳转偏移。
"""
import struct
import zlib
import sys

TARGET_SCRIPT_MARK = 'getItemFromMochiCoinsSlot0'
REPLACE_AT = 1397      # 相对 script 开头的偏移（来自反汇编）
REPLACE_LEN = 40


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


def build_replacement():
    """构造等长的替换字节"""
    def push_str(s):
        b = s.encode('utf-8')
        payload = bytes([0]) + b + b'\x00'
        return b'\x96' + struct.pack('<H', len(payload)) + payload

    def push_int(v):
        payload = bytes([7]) + struct.pack('<i', v)
        return b'\x96' + struct.pack('<H', len(payload)) + payload

    out = b''
    # push "-", 1, "Gamble-"
    payload = bytes([0]) + b'-' + b'\x00'
    payload += bytes([7]) + struct.pack('<i', 1)
    payload += bytes([0]) + b'Gamble-' + b'\x00'
    out += b'\x96' + struct.pack('<H', len(payload)) + payload

    # push "split" + callMethod
    out += push_str('split')
    out += b'\x52'

    # 补齐到 40 字节：push 0.0 / pop
    pad = REPLACE_LEN - len(out)
    if pad != 9:
        raise SystemExit('补齐长度不对：需要 9，实际 %d' % pad)
    out += push_int(0) + b'\x17'
    assert len(out) == REPLACE_LEN, len(out)
    return out


def patch(src, dst):
    raw = open(src, 'rb').read()
    data, sig = decompress(raw)
    magic = raw[:3]
    version = raw[3]

    pos = header_end(data)
    total = len(data)
    patched = False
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
        body_start = pos
        body = data[pos:pos + ln]
        pos += ln

        if code == 59:  # DoInitAction
            script = body[2:]
            # 判断是不是目标脚本：常量池里有没有那个函数名
            if TARGET_SCRIPT_MARK.encode() in script and REPLACE_AT + REPLACE_LEN <= len(script):
                # 校验一下目标位置确实是 push
                if script[REPLACE_AT] == 0x96:
                    new_bytes = build_replacement()
                    old = script[REPLACE_AT:REPLACE_AT + REPLACE_LEN]
                    print('原字节:', old.hex())
                    print('新字节:', new_bytes.hex())
                    data = data[:body_start + 2 + REPLACE_AT] + new_bytes + data[body_start + 2 + REPLACE_AT + REPLACE_LEN:]
                    patched = True
                    break
        if code == 0:
            break

    if not patched:
        raise SystemExit('没找到目标位置，未修改')

    # 重新封装
    # 注意：头部 FileLength 是「解压后的总长度」，不是压缩后的大小。
    # 这里必须用 len(data)，写成 len(new_body) 会让 Ruffle 按压缩尺寸去截断。
    new_body = zlib.compress(data, 9) if sig == 'CWS' else data
    out = magic + bytes([version]) + struct.pack('<I', 8 + len(data)) + new_body
    open(dst, 'wb').write(out)
    print('已写出:', dst, '大小 %.1fMB' % (len(out) / 1048576))


if __name__ == '__main__':
    patch(sys.argv[1], sys.argv[2])
