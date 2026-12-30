# -*- coding: utf-8 -*-
"""
v29（基于 v28）：
A. 村庄宝箱（点券箱 Gamble，脚本 ChestMochiCoins）：
   - 品质三档改：橙 60%（原40）/ 蓝 25%（原30）/ 套装 15%（原普通30）
   - 普通档不再生成普通装备：r12>=85 时标记 reg8=1，类别改随机 8（武器b/s/a、盾、衣、盔、手、靴，均为有套装表的类型）
   - 物品生成完（跳到 5092 新插入的 CONV）后：按类别选套装字母组随机取字母 -> item.pack / times=0 / setPackAttrib() / setPrice() / setString()
   - 词条概率保持原抽奖逻辑（保底3次+4次50%追加，随机槽位）；词条数值 random(3)+1 -> random(3)+2（1~3 变 2~4）
B. 本地商城 showShop：拆两页（装备16件 / 杂物21条），面板底部（关闭X左边）两个页签切换
"""
import struct, zlib, hashlib, sys, re
sys.path.insert(0, 'work')
from avm_asm import *
import dis_avm1
KNOWN=set(dis_avm1.OP.keys())|set(OPN.keys())

SRC = 'work/v28_final.swf'
DST = 'work/v29_final.swf'

# ============ helpers ============
def chain(*names):
    out = push(ts('_root')) + bytes([GETVAR])
    for n in names:
        out += push(ts(n)) + bytes([GETMEM])
    return out
def getR(name): return chain(name)
def getv():
    """returns bytes pushing _root"""
    return push(ts('_root')) + bytes([GETVAR])
def prop(obj, name): return obj + push(ts(name)) + bytes([GETMEM])
def setprop_raw(obj, name, val): return obj + push(ts(name)) + val + bytes([SETMEM])
def newobj(): return push(ti(0), ts('Object')) + bytes([NEWOBJ])
def proto_method(cls, method):
    return push(ts('_global')) + bytes([GETVAR]) + push(ts(cls)) + bytes([GETMEM]) + push(ts('prototype')) + bytes([GETMEM]) + push(ts(method)) + bytes([GETMEM])
def callm(obj, name, args):
    out = b''
    for x in reversed(args): out += x
    out += push(ti(len(args))) + obj + push(ts(name)) + bytes([CALL])
    return out
def call_with(a, selfcode, fncode):
    a.raw(selfcode + push(ti(1)) + fncode + push(ts('call')) + bytes([CALL]) + bytes([POP]))
def setreg(a, r, expr):
    a.raw(expr); a.raw(store(r)); a.raw(bytes([POP]))
def guard(a, expr, target='MSG'):
    a.raw(expr + push(TUNDEF) + bytes([EQ2])); a.iff(target)
def incr_reg(a, r):
    a.raw(push(tr(r)) + bytes([INC]) + store(r) + bytes([POP]))

# ============ A. Gamble CONV / NEWBLK ============
def build_conv():
    a = Asm()
    a.raw(push(tr(8), ti(1)) + bytes([EQ2, NOT])); a.iff('RET')       # if (grade != 1) return
    a.raw(push(tr(6), ti(3)) + bytes([LESS2])); a.iff('W')            # reg6 < 3  weapons
    a.raw(push(tr(6), ti(3)) + bytes([EQ2])); a.iff('S')              # == 3 shield
    a.raw(push(tr(6), ti(6)) + bytes([EQ2])); a.iff('G')              # == 6 glove
    a.jmp('A')
    a.label('W'); setreg(a, 10, push(ts('abfghiklno'))); a.jmp('PICK')
    a.label('S'); setreg(a, 10, push(ts('jo'))); a.jmp('PICK')
    a.label('G'); setreg(a, 10, push(ts('abcdefghijklmnp'))); a.jmp('PICK')
    a.label('A'); setreg(a, 10, push(ts('abcdefghijklmnop')))
    a.label('PICK')
    setreg(a, 11, push(tr(10)) + push(ts('length')) + bytes([GETMEM]))   # reg11 = letters.length
    a.raw(push(tr(11)) + bytes([RANDOM]) + store(12) + bytes([POP]))    # reg12 = random(len)
    a.raw(push(tr(12), ti(1), tr(10), ts('charAt')) + bytes([CALL]) + store(9) + bytes([POP]))  # reg9 = charAt
    a.raw(push(tr(13), ts('pack'), tr(9)) + bytes([SETMEM]))
    a.raw(push(tr(13), ts('times'), ti(0)) + bytes([SETMEM]))
    a.raw(push(ti(0), tr(13), ts('setPackAttrib')) + bytes([CALL, POP]))
    a.raw(push(ti(0), tr(13), ts('setPrice')) + bytes([CALL, POP]))
    a.raw(push(ti(0), tr(13), ts('setString')) + bytes([CALL, POP]))
    a.label('RET')
    a.raw(bytes([RET]))
    return a.build()

def build_newblock():
    a = Asm()
    a.raw(push(ti(100)) + bytes([RANDOM]) + store(12) + bytes([POP]))
    a.raw(push(tr(12), ti(60)) + bytes([LESS2, NOT])); a.iff('E1')
    a.raw(push(ti(3)) + store(8) + bytes([POP]))
    a.raw(push(ti(12)) + bytes([RANDOM]) + store(6) + bytes([POP]))
    a.jmp('END')
    a.label('E1')
    a.raw(push(tr(12), ti(85)) + bytes([LESS2, NOT])); a.iff('E2')
    a.raw(push(ti(2)) + store(8) + bytes([POP]))
    a.raw(push(ti(12)) + bytes([RANDOM]) + store(6) + bytes([POP]))
    a.jmp('END')
    a.label('E2')
    a.raw(push(ti(1)) + store(8) + bytes([POP]))
    a.raw(push(ti(8)) + bytes([RANDOM]) + store(6) + bytes([POP]))
    a.label('END')
    return a.build()

# ============ B. showShop two pages ============
def build_shopGo():
    a = Asm()
    a.raw(getR('__shopPg') + push(tr(8)) + bytes([EQ2])); a.iff('RET')
    setreg(a, 9, getR('__shopNpc'))
    setreg(a, 10, getR('__shopPages'))
    # clear loop 0..40
    setreg(a, 11, push(ti(0)))
    a.label('CLR')
    a.raw(push(tr(11), ti(41)) + bytes([LESS2, NOT])); a.iff('CLRE')
    cel = getR('ui') + push(ts('storeItem'), tr(11)) + bytes([ADD2]) + bytes([GETMEM])
    setreg(a, 12, cel)
    a.raw(push(tr(12), TUNDEF) + bytes([EQ2])); a.iff('SKIP')
    a.raw(callm(push(tr(12)), 'removeMovieClip', []) + bytes([POP]))
    a.label('SKIP')
    incr_reg(a, 11)
    a.jmp('CLR')
    a.label('CLRE')
    # arr = pages[p]
    setreg(a, 10, push(tr(10), tr(8)) + bytes([GETMEM]))
    # npc.goods = arr
    a.raw(push(tr(9), ts('goods'), tr(10)) + bytes([SETMEM]))
    # _root.ui.dlgSellStuff.goods = arr
    a.raw(prop(getR('ui'), 'dlgSellStuff') + push(ts('goods'), tr(10)) + bytes([SETMEM]))
    # attach loop
    setreg(a, 11, push(ti(0)))
    a.label('ATT')
    a.raw(push(tr(11)) + prop(push(tr(10)), 'length') + bytes([LESS2, NOT])); a.iff('ATTE')
    a.raw(push(tr(10), tr(11)) + bytes([GETMEM]) + push(TUNDEF) + bytes([EQ2])); a.iff('ATTSK')
    namecode = push(ts('storeItem'), tr(11)) + bytes([ADD2])
    depthcode = push(ti(0)) + getR('ui') + push(ts('getNextHighestDepth')) + bytes([CALL])
    setreg(a, 12, callm(getR('ui'), 'attachMovie', [push(ts('item')), namecode, depthcode]))
    a.raw(push(tr(12), ts('storeItem'), TTRUE) + bytes([SETMEM]))
    a.raw(push(tr(12), ts('npc'), tr(9)) + bytes([SETMEM]))
    argitem = push(tr(10), tr(11)) + bytes([GETMEM]) + push(ti(0)) + bytes([GETMEM])
    a.raw(callm(push(tr(12)), 'setAttrib', [argitem]) + bytes([POP]))
    a.raw(callm(push(tr(12)), 'setPosition', [push(tr(11))]) + bytes([POP]))
    argamt = push(tr(10), tr(11)) + bytes([GETMEM]) + push(ti(1)) + bytes([GETMEM])
    a.raw(callm(push(tr(12)), 'setAmount', [argamt]) + bytes([POP]))
    a.label('ATTSK')
    incr_reg(a, 11)
    a.jmp('ATT')
    a.label('ATTE')
    # _root.__shopPg = p
    a.raw(push(ts('_root')) + bytes([GETVAR]) + push(ts('__shopPg'), tr(8)) + bytes([SETMEM]))
    # _root.__shopPaint()
    a.raw(push(ti(0)) + getR('__shopPaint') + bytes([CALLFN, POP]))
    a.label('RET')
    a.raw(bytes([RET]))
    return a.build()

def build_shopPaint():
    a = Asm()
    setreg(a, 8, push(ti(0)))
    a.label('L')
    a.raw(push(tr(8), ti(2)) + bytes([LESS2, NOT])); a.iff('LE')
    setreg(a, 9, prop(getR('ui'), 'dlgSellStuff') + push(ts('shopTab'), tr(8)) + bytes([ADD2]) + bytes([GETMEM]))
    setreg(a, 10, getR('__shopPg') + push(tr(8)) + bytes([EQ2]))
    a.raw(callm(push(tr(9)), 'clear', []) + bytes([POP]))
    a.raw(push(tr(10))); a.iff('SEL')
    a.raw(callm(push(tr(9)), 'lineStyle', [push(ti(1)), push(ti(0xffcf7a)), push(ti(100))]) + bytes([POP]))
    a.raw(callm(push(tr(9)), 'beginFill', [push(ti(0x8a5a2a)), push(ti(95))]) + bytes([POP]))
    a.jmp('DRAW')
    a.label('SEL')
    a.raw(callm(push(tr(9)), 'lineStyle', [push(ti(1)), push(ti(0x7a6247)), push(ti(100))]) + bytes([POP]))
    a.raw(callm(push(tr(9)), 'beginFill', [push(ti(0x2b241d)), push(ti(95))]) + bytes([POP]))
    a.label('DRAW')
    pts = [(0, 0), (60, 0), (60, 18), (0, 18), (0, 0)]
    for i, (x, y) in enumerate(pts):
        a.raw(callm(push(tr(9)), 'moveTo' if i == 0 else 'lineTo', [push(ti(x)), push(ti(y))]) + bytes([POP]))
    a.raw(callm(push(tr(9)), 'endFill', []) + bytes([POP]))
    setreg(a, 11, prop(push(tr(9)), 't'))
    a.raw(push(tr(10))); a.iff('TSEL')
    a.raw(push(tr(11), ts('textColor'), ti(0xa89880)) + bytes([SETMEM]))
    a.jmp('TDONE')
    a.label('TSEL')
    a.raw(push(tr(11), ts('textColor'), ti(0xfff2d0)) + bytes([SETMEM]))
    a.label('TDONE')
    incr_reg(a, 8)
    a.jmp('L')
    a.label('LE')
    a.raw(bytes([RET]))
    return a.build()

def build_showShop():
    a = Asm()
    # guards (同 v14)
    guard(a, chain('game'))
    guard(a, chain('game', 'map'))
    guard(a, chain('game', 'map', 'player'))
    guard(a, chain('game', 'map', 'player', 'money'))
    guard(a, chain('game', 'map', 'player', 'chapter'))
    guard(a, chain('game', 'map', 'player', 'inventoryList'))
    # A = {} ; A.goods=[] ; Npc铁匠.updateStore.call(A)
    setreg(a, 8, newobj())
    a.raw(push(tr(8), ts('goods')) + push(ti(0)) + bytes([INITARR, SETMEM]))
    call_with(a, push(tr(8)), proto_method('Npc铁匠', 'updateStore'))
    # B = {} ; B.goods=[] ; Npc巫女.updateStore.call(B)
    setreg(a, 9, newobj())
    a.raw(push(tr(9), ts('goods')) + push(ti(0)) + bytes([INITARR, SETMEM]))
    call_with(a, push(tr(9)), proto_method('Npc巫女', 'updateStore'))
    # reg12 = B.goods (misc list, 保留引用)
    setreg(a, 12, prop(push(tr(9)), 'goods'))
    # reg10 = P0 = [] ; loop W.push([A.goods[i], 1])
    setreg(a, 10, push(ti(0)) + bytes([INITARR]))
    setreg(a, 11, push(ti(0)))
    a.label('LOOP')
    a.raw(push(tr(11)) + prop(push(tr(8)), 'goods') + push(ts('length')) + bytes([GETMEM, LESS2, NOT])); a.iff('LOOPE')
    pair = push(ti(1)) + (push(tr(8)) + push(ts('goods')) + bytes([GETMEM]) + push(tr(11)) + bytes([GETMEM])) + push(ti(2)) + bytes([INITARR])
    a.raw(pair + push(ti(1)) + push(tr(10)) + push(ts('push')) + bytes([CALL, POP]))
    incr_reg(a, 11)
    a.jmp('LOOP')
    a.label('LOOPE')
    # _root.__shopPages = [P0, misc]
    a.raw(push(ts('_root')) + bytes([GETVAR]) + push(ts('__shopPages'), tr(12), tr(10), ti(2)) + bytes([INITARR, SETMEM]))
    a.raw(push(ts('_root')) + bytes([GETVAR]) + push(ts('__shopPg'), ti(0)) + bytes([SETMEM]))
    # B.goods = P0 ; __shopNpc = B
    a.raw(push(tr(9), ts('goods'), tr(10)) + bytes([SETMEM]))
    a.raw(push(ts('_root')) + bytes([GETVAR]) + push(ts('__shopNpc'), tr(9)) + bytes([SETMEM]))
    # Npc巫女.showStore.call(B)
    call_with(a, push(tr(9)), proto_method('Npc巫女', 'showStore'))
    # reg8 = dialog = _root.ui.dlgSellStuff
    setreg(a, 8, chain('ui', 'dlgSellStuff'))
    # tabs loop k=0,1
    setreg(a, 11, push(ti(0)))
    a.label('TLOOP')
    a.raw(push(tr(11), ti(2)) + bytes([LESS2, NOT])); a.iff('TLOOPE')
    namecode = push(ts('shopTab'), tr(11)) + bytes([ADD2])
    depthcode = push(ti(0)) + push(tr(8)) + push(ts('getNextHighestDepth')) + bytes([CALL])
    setreg(a, 10, callm(push(tr(8)), 'createEmptyMovieClip', [namecode, depthcode]))
    xcode = push(tr(11), ti(64)) + bytes([MUL]) + push(ti(22)) + bytes([ADD2])
    a.raw(push(tr(10), ts('_x')) + xcode + bytes([SETMEM]))
    a.raw(push(tr(10), ts('_y'), ti(24)) + bytes([SETMEM]))
    a.raw(callm(push(tr(10)), 'createTextField', [push(ts('t')), push(ti(1)), push(ti(0)), push(ti(1)), push(ti(60)), push(ti(16))]) + bytes([POP]))
    setreg(a, 12, prop(push(tr(10)), 't'))
    a.raw(push(tr(12), ts('size'), ti(13)) + bytes([SETMEM]))
    a.raw(push(tr(12), ts('selectable'), TFALSE) + bytes([SETMEM]))
    a.raw(push(tr(11), ti(0)) + bytes([EQ2])); a.iff('TXT1')
    a.raw(push(tr(12), ts('text'), ts('杂物')) + bytes([SETMEM])); a.jmp('TXTD')
    a.label('TXT1')
    a.raw(push(tr(12), ts('text'), ts('装备')) + bytes([SETMEM]))
    a.label('TXTD')
    # handlers
    def fnhandler(K):
        body = push(ti(K)) + push(ti(1)) + getR('__shopGo') + bytes([CALLFN, POP, RET])
        return fn2([], 14, 0, body)
    f0 = fnhandler(0); f1 = fnhandler(1)
    a.raw(push(tr(11), ti(0)) + bytes([EQ2])); a.iff('K1')
    a.raw(push(tr(10), ts('onRelease')) + f0 + bytes([SETMEM]))
    a.raw(prop(push(tr(10)), 't') + push(ts('onRelease')) + f0 + bytes([SETMEM]))
    a.jmp('KDONE')
    a.label('K1')
    a.raw(push(tr(10), ts('onRelease')) + f1 + bytes([SETMEM]))
    a.raw(prop(push(tr(10)), 't') + push(ts('onRelease')) + f1 + bytes([SETMEM]))
    a.label('KDONE')
    incr_reg(a, 11)
    a.jmp('TLOOP')
    a.label('TLOOPE')
    # _root.__shopGo = function(p){...}
    go = fn2([(8, 'p')], 14, 0, build_shopGo())
    paint = fn2([], 14, 0, build_shopPaint())
    a.raw(push(ts('_root')) + bytes([GETVAR]) + push(ts('__shopGo')) + go + bytes([SETMEM]))
    a.raw(push(ts('_root')) + bytes([GETVAR]) + push(ts('__shopPaint')) + paint + bytes([SETMEM]))
    # _root.__shopPaint()
    a.raw(push(ti(0)) + getR('__shopPaint') + bytes([CALLFN, POP]))
    a.jmp('END2')
    a.label('MSG')
    a.raw(push(ti(2), ts('请先读取进度进入游戏，再点游戏内菜单→装备商店'), ti(2)) + getv() + push(ts('newMessage')) + bytes([CALL, POP]))
    a.label('END2')
    a.raw(bytes([RET]))
    return a.build()

# ============ 构包 ============
ARG_OPS={0x96,0x99,0x9D,0x87,0x88,0x8E,0x9B,0x81,0x8C,0x83,0x94,0x8F}
def scan_script(sc):
    """按 AVM1 规则扫描：>=0x80 带 u16 长度；0x8e/0x9b 的函数体另计并递归扫描"""
    starts=set(); branches=[]; defs=[]
    def walk(start,end):
        pos=start
        while pos<end:
            s=pos; starts.add(s); ac=sc[pos]; pos+=1
            if ac>=0x80:
                ln=struct.unpack('<H',sc[pos:pos+2])[0]; pos+=2
                if pos+ln>end: raise SystemExit('length overrun at %d'%(s))
                if ac==0x8e:
                    q=pos
                    z=sc.index(b'\x00',q); fname=sc[q:z].decode('utf8','replace'); q=z+1
                    np_=struct.unpack('<H',sc[q:q+2])[0]; q+=2; nr=sc[q]; q+=1; fl=struct.unpack('<H',sc[q:q+2])[0]; q+=2
                    for _ in range(np_):
                        q+=1; z=sc.index(b'\x00',q); q=z+1
                    cs=struct.unpack('<H',sc[q:q+2])[0]; q+=2
                    # body starts at header start + 3 + ln (= q after cs u16)
                    assert q==pos+ln, (s,q,pos+ln)
                    defs.append((s,fname,nr,fl,q,cs))
                    walk(q,q+cs)
                    pos=q+cs
                elif ac==0x9b:
                    q=pos; z=sc.index(b'\x00',q); q=z+1
                    np_=struct.unpack('<H',sc[q:q+2])[0]; q+=2
                    for _ in range(np_):
                        z=sc.index(b'\x00',q); q=z+1
                    cs=struct.unpack('<H',sc[q:q+2])[0]; q+=2
                    pos=q+cs
                else:
                    if ac in (0x99,0x9d):
                        off=struct.unpack('<h',sc[pos:pos+2])[0]
                        branches.append((s,ac,pos+ln+off))
                    pos+=ln
    walk(0,len(sc))
    return starts, branches, defs

def iter_tags(data):
    p=(5+4*(data[0]>>3)+7)//8+4
    while p<len(data)-1:
        hdr=p; cl=struct.unpack('<H',data[p:p+2])[0]; p+=2
        code=cl>>6; ln=cl&0x3f
        if ln==0x3f: ln=struct.unpack('<I',data[p:p+4])[0]; p+=4
        bs=p; p+=ln
        if code==0: break
        yield (hdr,code,bs,ln)

def main():
    raw=open(SRC,'rb').read()
    assert raw[:3]==b'CWS'
    data=bytearray(zlib.decompress(raw[8:]))
    version=raw[3]

    # ---------- Step1: showShop ----------
    tag_ss=None
    for (hdr,code,bs,ln) in iter_tags(data):
        if code==12:
            body=bytes(data[bs:bs+ln])
            if b'showShop\x00' in body and b'getItemCallBackFun' in body:
                tag_ss=(hdr,code,bs,ln); break
    assert tag_ss is not None
    hdr,code,bs,ln=tag_ss
    sc=bytes(data[bs:bs+ln])
    i=sc.find(b'showShop\x00')
    assert i>0 and sc[i-3]==0x8e
    hs=i-3
    q=hs+3
    z=sc.index(b'\x00',q); q=z+1
    nparams=struct.unpack('<H',sc[q:q+2])[0]; q+=2
    nregs_off=q; nregs=sc[q]; q+=1
    flags=struct.unpack('<H',sc[q:q+2])[0]; q+=2
    assert nparams==0, nparams
    cs_off=q; old_cs=struct.unpack('<H',sc[q:q+2])[0]; q+=2
    body_start=q; old_end=q+old_cs
    print('[showShop] hdr',hs,'nregs',nregs,'flags',hex(flags),'old_cs',old_cs,'body',body_start,old_end)
    new_body=build_showShop()
    new_hdr=bytearray(sc[hs:body_start])
    new_hdr[nregs_off-hs]=14
    struct.pack_into('<H', new_hdr, cs_off-hs, len(new_body))
    new_sc=sc[:hs]+bytes(new_hdr)+new_body+sc[old_end:]
    assert len(new_sc)==len(sc)-old_cs+len(new_body)
    new_tag=struct.pack('<H',(12<<6)|0x3f)+struct.pack('<I',len(new_sc))+new_sc
    data=data[:hdr]+new_tag+data[bs+ln:]
    print('[showShop] script',len(sc),'->',len(new_sc),'data len',len(data))

    # ---------- Step2: Gamble ----------
    tag_g=None
    for (hdr,code,bs,ln) in iter_tags(data):
        if code==59:
            body=bytes(data[bs:bs+ln])
            if b'getItemFromMochiCoinsSlot0' in body and b'ChestMochiCoins' in body:
                tag_g=(hdr,code,bs,ln); break
    assert tag_g is not None
    hdr,code,bs,ln=tag_g
    sprite_id=bytes(data[bs:bs+2])
    sc=bytearray(data[bs+2:bs+ln])
    assert len(sc)==7226, len(sc)
    assert sc[1386]==0x8e
    cs=struct.unpack('<H',sc[1395:1397])[0]
    assert cs==3695, cs
    starts, branches, defs = scan_script(bytes(sc))
    assert all(b[2] in starts for b in branches)
    assert 1937 in starts and 2048 in starts and 4717 in starts and 5012 in starts
    assert sc[4717]==0x99 and sc[4718]==0x02 and sc[4719]==0x00
    off4717=struct.unpack('<h',sc[4720:4722])[0]
    assert 4722+off4717==5012, off4717

    # 2a. 属性数值 1 -> 2（7 处：push int 1 + add2）
    hits=[]; k=2418
    pat=b'\x96\x05\x00\x07\x01\x00\x00\x00\x47'
    while True:
        j=sc.find(pat,k,2704)
        if j<0: break
        hits.append(j); k=j+1
    print('[Gamble] attr value sites:',len(hits),hits)
    assert len(hits)==7, hits
    for j in hits:
        struct.pack_into('<i', sc, j+4, 2)

    NEWBLK=build_newblock(); CONV=build_conv()
    delta1=len(NEWBLK)-111; L=len(CONV)
    print('[Gamble] newblock',len(NEWBLK),'delta1',delta1,'conv',L)

    out=bytearray()
    out+=sc[:1937]
    out+=NEWBLK
    out+=sc[2048:4717]
    pos4717=len(out)
    assert pos4717==4717+delta1
    out+=b'\x99\x02\x00\x00\x00'
    out+=sc[4722:5012]
    out+=b'\x3e'*(5092-5012)   # 5012: 改成 return；之后原 trace 区填 0x3e（死代码，仅保持扫描线性可读）
    conv_pos=len(out)
    assert conv_pos==5092+delta1
    out+=CONV
    out+=sc[5092:]
    assert len(out)==len(sc)+delta1+L

    def newpos(o):
        if o==1937: return 1937
        assert not (1937<o<2048), o
        q=o
        if o>=2048: q+=delta1
        if o>=5092: q+=L
        return q
    # 4717 jump -> CONV
    off=conv_pos-(pos4717+5)
    out[pos4717:pos4717+5]=bytes([0x99,0x02,0x00])+struct.pack('<h',off)
    # 重映射原脚本里的所有分支
    nfix=0
    for (src,op,tgt) in branches:
        if 1937<=src<2048 or src==4717: continue
        ns=newpos(src); nt=newpos(tgt)
        o2=nt-(ns+5)
        assert -32768<=o2<=32767
        assert out[ns]==op, (src,op,out[ns])
        out[ns:ns+5]=bytes([op,0x02,0x00])+struct.pack('<h',o2)
        nfix+=1
    # codeSize 更新
    struct.pack_into('<H', out, 1395, 3695+delta1+L)
    print('[Gamble] branches remapped',nfix,'new script len',len(out))

    # rebuild tag 59 (long form)
    new_body = sprite_id + bytes(out)
    new_tag = struct.pack('<H',(59<<6)|0x3f)+struct.pack('<I',len(new_body))+new_body
    data = data[:hdr]+new_tag+data[bs+ln:]

    outswf = b'CWS'+bytes([version])+struct.pack('<I',8+len(data))+zlib.compress(bytes(data),9)
    open(DST,'wb').write(outswf)
    print('written',DST,len(outswf),'data',len(data),'md5',hashlib.md5(outswf).hexdigest())

if __name__=='__main__':
    main()
