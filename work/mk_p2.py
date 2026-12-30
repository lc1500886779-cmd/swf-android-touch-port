import struct
def pstr(s):
    b=s.encode(); return b'\x96'+struct.pack('<H',len(b)+2)+b'\x00'+b+b'\x00'
def pint(n): return b'\x96\x05\x00\x07'+struct.pack('<i',n)
def sr(r): return b'\x87\x01\x00'+bytes([r])
GETVAR,GETMEM,SETMEM,CALL,POP=0x1c,0x4e,0x4f,0x52,0x17
def gv(n): return pstr(n)+bytes([GETVAR])
def prop(o,n): return o+pstr(n)+bytes([GETMEM])
glob=gv('_global')
# function body: reg1=so; so.data.t=getTime; flush
body=(pstr('p2')+pint(1)+gv('SharedObject')+pstr('getLocal')+bytes([CALL])+sr(1)
      +prop(preg:=bytes([0x96,0x02,0x00,0x04])+b'\x01','data')+pstr('t')+bytes([0x34])+bytes([SETMEM])
      +pint(0)+bytes([0x96,0x02,0x00,0x04])+b'\x01'+pstr('flush')+bytes([CALL,POP])
      +b'\x00')
meta=b'__p2\x00'+struct.pack('<H',0)+bytes([1])+struct.pack('<H',0)
fn=bytes([0x8e])+struct.pack('<H',len(meta)+2)+meta+struct.pack('<H',len(body))+body
code=(glob+pstr('__p2')+fn+bytes([SETMEM])
      +glob+pstr('__p2t')+pint(0)+glob+pstr('__p2')+bytes([CALL])+bytes([POP])+bytes([SETMEM])
      +b'\x00')
tag=struct.pack('<HI',(12<<6)|0x3f,len(code))+code
show=b'\x40\x00\x00\x00'; end=b'\x00\x00'
body2=b'\x08\x00'+b'\x00\x18'+struct.pack('<H',1)+tag+show+end
swf=b'FWS'+bytes([7])+struct.pack('<I',8+len(body2))+body2
open('site/__p2.swf','wb').write(swf)
open('site/__p2.html','w',encoding='utf-8').write('''<!doctype html><meta charset="utf-8"><script src="ruffle.js"></script>
<script>window.RufflePlayer=window.RufflePlayer||{};window.RufflePlayer.config={autoplay:'on',unmuteOverlay:'hidden',logLevel:'error'};
addEventListener('load',()=>{const p=window.RufflePlayer.newest().createPlayer();document.body.appendChild(p);p.load('__p2.swf');});</script>''')
print('swf',len(swf))
