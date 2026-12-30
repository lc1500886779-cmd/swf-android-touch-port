# 诊断 v2：基于 v24，把诊断代码插到 main 脚本「可达的最后 end」之前（v21 hook 的 end 之前），
# 否则会落在 v21 hook 的 end 之后成为死代码（v24 的缩放钩子就是这样失效的）。
import struct, zlib, hashlib
raw=open('work/v24_minimap.swf','rb').read(); data=zlib.decompress(raw[8:])
p=(5+4*(data[0]>>3)+7)//8+4
while p<len(data)-1:
    hdr=p; cl=struct.unpack('<H',data[p:p+2])[0]; p+=2
    code=cl>>6; ln=cl&0x3f
    if ln==0x3f: ln=struct.unpack('<I',data[p:p+4])[0]; p+=4
    bs=p; body=data[p:p+ln]; p+=ln
    if code==0: break
    if code==12 and bs==6809148: tag_hdr=hdr; tag_len=ln; break
sc=body
# 找可达终点：v21 hook 的 end 在 1153932（sc 中）。切掉其后 v24 的死代码。
assert sc[1153932]==0x00, hex(sc[1153932])
head=sc[:1153932]

GETVAR,GETMEM,SETMEM,CALL,POP=0x1C,0x4E,0x4F,0x52,0x17
def sr(r): return b'\x87\x01\x00'+bytes([r])
EQ,NOT,IF,JUMP,UNDEF=0x49,0x12,0x9D,0x99,b'\x96\x01\x00\x03'
def pstr(s):
    b=s.encode(); return b'\x96'+struct.pack('<H',len(b)+2)+b'\x00'+b+b'\x00'
def pint(n): return b'\x96\x05\x00\x07'+struct.pack('<i',n)
def preg(r): return b'\x96\x02\x00\x04'+bytes([r])
def gv(n): return pstr(n)+bytes([GETVAR])
def prop(o,n): return o+pstr(n)+bytes([GETMEM])
def setprop(o,n,v): return o+pstr(n)+v+bytes([SETMEM])
ROOT=gv('_root'); GLOBAL=gv('_global'); UI=prop(ROOT,'ui')

items=[]
def emit(x): items.append(x)
def label(n): items.append(('label',n))
def iff(n): items.append(('if',n))
def jmp(n): items.append(('jump',n))

# ---- 顶层标记（立即执行，验证插入点可达）：写 SharedObject mmdiag.boot=1 ----
emit(setprop(GLOBAL,'__mmBootSo', pstr('mmdiag')+pint(1)+gv('SharedObject')+pstr('getLocal')+bytes([CALL])))
emit(prop(prop(GLOBAL,'__mmBootSo'),'data')+pstr('boot')+pint(1)+bytes([SETMEM]))
emit(pint(0)+prop(GLOBAL,'__mmBootSo')+pstr('flush')+bytes([CALL,POP]))

# ---- 函数体 ----
emit(UI+UNDEF+bytes([EQ])); iff('END')          # if ui==undefined goto END
emit(UI+sr(3))
emit(prop(preg(3),'miniMap')+UNDEF+bytes([EQ])); iff('END')
emit(prop(preg(3),'miniMap')+sr(2))
emit(pstr('mmdiag')+pint(1)+gv('SharedObject')+pstr('getLocal')+bytes([CALL])+sr(1))
D=lambda: prop(preg(1),'data')
def put(name, expr):
    emit(D()+pstr(name)+expr+bytes([SETMEM]))
put('x', prop(preg(2),'_x'))
put('y', prop(preg(2),'_y'))
put('w', prop(preg(2),'_width'))
put('h', prop(preg(2),'_height'))
put('xs', prop(preg(2),'_xscale'))
put('ys', prop(preg(2),'_yscale'))
put('rot', prop(preg(2),'_rotation'))
put('vis', prop(preg(2),'_visible'))
put('ux', prop(preg(3),'_x'))
put('uy', prop(preg(3),'_y'))
put('uw', prop(preg(3),'_width'))
put('uh', prop(preg(3),'_height'))
put('uxs', prop(preg(3),'_xscale'))
put('pname', prop(prop(preg(2),'_parent'),'_name'))
emit(ROOT+pint(1)+preg(2)+pstr('getBounds')+bytes([CALL])+sr(4))
put('bxMin', prop(preg(4),'xMin'))
put('bxMax', prop(preg(4),'xMax'))
put('byMin', prop(preg(4),'yMin'))
put('byMax', prop(preg(4),'yMax'))
emit(pint(0)+preg(1)+pstr('flush')+bytes([CALL,POP]))
label('END')
emit(b'\x00')

pos=0; labels={}
for it in items:
    if isinstance(it,bytes): pos+=len(it)
    elif it[0]=='label': labels[it[1]]=pos
    else: pos+=5
bf=bytearray(); pos=0
for it in items:
    if isinstance(it,bytes): bf+=it; pos+=len(it)
    elif it[0]=='label': continue
    else:
        kind,name=it
        off=labels[name]-(pos+5)
        bf+=bytes([IF if kind=='if' else JUMP,0x02,0x00])+struct.pack('<h',off); pos+=5
body_fn=bytes(bf)
meta=b'__mmDiag\x00'+struct.pack('<H',0)+bytes([0])+struct.pack('<H',0)
def_fn=bytes([0x8E])+struct.pack('<H',len(meta))+meta+struct.pack('<H',len(body_fn))+body_fn
hook=bytearray()
hook+=setprop(GLOBAL,'__mmDiagFn',def_fn)
hook+=setprop(GLOBAL,'__mmDiagTimer', prop(GLOBAL,'__mmDiagFn')+pint(500)+pint(2)+GLOBAL+pstr('setInterval')+bytes([CALL]))
hook+=bytes([0])   # 结尾 end -> 与后续原 end 一起安全

new_sc=head+bytes(hook)+sc[1153933:]
new_data=data[:tag_hdr]+struct.pack('<H',(12<<6)|0x3f)+struct.pack('<I',len(new_sc))+new_sc+data[bs+tag_len:]
out=raw[:3]+bytes([raw[3]])+struct.pack('<I',8+len(new_data))+zlib.compress(new_data,9)
open('work/v24diag_mm.swf','wb').write(out)
print('written', len(out), hashlib.md5(out).hexdigest(), 'hook', len(hook), 'head', len(head))
