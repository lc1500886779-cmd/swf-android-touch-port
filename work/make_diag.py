import struct,zlib,hashlib
raw=open('work/v13_final.swf','rb').read(); data=zlib.decompress(raw[8:])
p=(5+4*(data[0]>>3)+7)//8+4
while p<len(data)-1:
    hdr=p; cl=struct.unpack('<H',data[p:p+2])[0]; p+=2
    code=cl>>6; ln=cl&0x3f
    if ln==0x3f: ln=struct.unpack('<I',data[p:p+4])[0]; p+=4
    bs=p; p+=ln
    if code==12 and bs==6483037: tag_hdr,tag_body,tag_len=hdr,bs,ln; break
sc=bytearray(data[tag_body:tag_body+tag_len])
def pstr(s):
    b=s.encode('utf-8'); return b'\x96'+struct.pack('<H',len(b)+2)+b'\x00'+b+b'\x00'
def pint(n): return b'\x96'+struct.pack('<H',5)+b'\x07'+struct.pack('<i',n)
def rootvar(): return pstr('_root')+b'\x1c'
def getm(o,n): return o+pstr(n)+b'\x4e'
G=rootvar(); game=getm(G,'game'); mp=getm(game,'map'); pl=getm(mp,'player')
UNDEF=b'\x96\x01\x00\x03'; EQ=b'\x48'  # dummy
code=pstr('')
def add(expr_bytes):
    global code
    code+=expr_bytes+b'\x47'  # Add2
# msg = "G:"+ (game==undefined) ...
parts=[('G:', game+b'\x96\x01\x00\x03'+b'\x49'),
       (' M:', mp+b'\x96\x01\x00\x03'+b'\x49'),
       (' P:', pl+b'\x96\x01\x00\x03'+b'\x49'),
       (' $:', getm(pl,'money')+b'\x96\x01\x00\x03'+b'\x49'),
       (' C:', getm(pl,'chapter')+b'\x96\x01\x00\x03'+b'\x49'),
       (' I:', getm(pl,'inventoryList')+b'\x96\x01\x00\x03'+b'\x49')]
# stack: start with "" then for each: push label; add2; push bool; add2
import re
code=pstr('')
for lab,expr in parts:
    code+=pstr(lab)+b'\x47'
    code+=expr+b'\x47'
# msg at top; call _root.newMessage(msg,100)
code+=pint(100)+pstr('_root')+b'\x1c'+pstr('newMessage')+b'\x52\x17'   # args: msg already on stack? stack layout: need [arg1,args0...]
