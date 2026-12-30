# 标准 AVM1 反汇编（SWF spec / Ruffle opcode 数值）
import struct, zlib, sys
OP = {0x00:'end',0x04:'nextFrame',0x05:'prevFrame',0x06:'play',0x07:'stop',0x08:'toggleQuality',0x09:'stopSounds',
0x0A:'add',0x0B:'subtract',0x0C:'multiply',0x0D:'divide',0x0E:'equals',0x0F:'less',0x10:'and',0x11:'or',
0x12:'not',0x13:'stringEquals',0x14:'stringLength',0x15:'stringExtract',0x17:'pop',0x18:'toInteger',
0x1C:'getVariable',0x1D:'setVariable',0x20:'setTarget2',0x21:'stringAdd',0x22:'getProperty',0x23:'setProperty',
0x24:'cloneSprite',0x25:'removeSprite',0x26:'trace',0x27:'startDrag',0x28:'endDrag',0x29:'stringLess',
0x30:'random',0x31:'mbStringLength',0x32:'charToAscii',0x33:'asciiToChar',0x34:'getTime',0x35:'mbStringExtract',
0x36:'mbCharToAscii',0x37:'mbAsciiToChar',0x3A:'delete',0x3B:'delete2',0x3C:'defineLocal',0x3D:'callFunction',
0x3E:'return',0x3F:'modulo2',0x40:'newObject',0x41:'defineLocal2',0x42:'initArray',0x43:'initObject',
0x44:'typeof',0x45:'targetPath',0x46:'enumerate',0x47:'add2',0x48:'less2',0x49:'equals2',0x4A:'toNumber',
0x4B:'toString',0x4C:'pushDuplicate',0x4D:'stackSwap',0x4E:'getMember',0x4F:'setMember',0x50:'increment',
0x51:'decrement',0x52:'callMethod',0x53:'newMethod',0x54:'instanceOf',0x55:'enumerate2',
0x60:'bitAnd',0x61:'bitOr',0x62:'bitXor',0x63:'bitLShift',0x64:'bitRShift',0x65:'bitURShift',
0x66:'strictEquals',0x67:'greater',0x68:'stringGreater',0x69:'extends',
0x81:'gotoFrame',0x83:'getUrl',0x87:'storeRegister',0x88:'constantPool',0x8A:'waitForFrame',0x8B:'setTarget',
0x8C:'gotoLabel',0x8D:'waitForFrame2',0x8E:'defineFunction2',0x8F:'try',0x94:'with',0x96:'push',0x99:'jump',
0x9A:'getUrl2',0x9B:'defineFunction',0x9D:'if',0x9E:'call',0x9F:'gotoFrame2'}
# 单字节无参数的
SIMPLE = set([0x00,0x04,0x05,0x06,0x07,0x08,0x09,0x0A,0x0B,0x0C,0x0D,0x0E,0x0F,0x10,0x11,0x12,0x13,0x14,0x15,0x17,0x18,
0x1C,0x1D,0x20,0x21,0x22,0x23,0x24,0x25,0x26,0x27,0x28,0x29,0x30,0x31,0x32,0x33,0x34,0x35,0x36,0x37,0x3A,0x3B,0x3C,
0x3D,0x3E,0x40,0x41,0x42,0x43,0x44,0x45,0x46,0x47,0x48,0x49,0x4A,0x4B,0x4C,0x4D,0x4E,0x4F,0x50,0x51,0x52,0x53,0x54,0x55,0x60,0x61,0x62,0x63,0x64,0x65,
0x66,0x67,0x68,0x69,0x9A])

def parse_push(arg, pool):
    out=[]; i=0; n=len(arg)
    while i<n:
        t=arg[i]; i+=1
        if t==0:
            e=arg.find(b'\x00', i)
            if e<0: e=n
            out.append('"'+arg[i:e].decode('utf-8','replace')+'"'); i=e+1
        elif t==1: out.append('%.3g'%struct.unpack('<f',arg[i:i+4])[0]); i+=4
        elif t==2: out.append('null')
        elif t==3: out.append('undefined')
        elif t==4: out.append('reg%d'%arg[i]); i+=1
        elif t==5: out.append('true' if arg[i] else 'false'); i+=1
        elif t==6: out.append('%.6g'%struct.unpack('<d',arg[i:i+8])[0]); i+=8
        elif t==7: out.append(str(struct.unpack('<i',arg[i:i+4])[0])); i+=4
        elif t==8:
            k=arg[i]; i+=1; out.append('c[%d]="%s"'%(k, pool[k] if k<len(pool) else '?'))
        elif t==9:
            k=struct.unpack('<H',arg[i:i+2])[0]; i+=2; out.append('c[%d]="%s"'%(k, pool[k] if k<len(pool) else '?'))
        else:
            out.append('<?%02x>'%t); break
    return ' '.join(out)

class Dis:
    def __init__(self, sc, base=0):
        self.sc=sc; self.base=base; self.pool=[]; self.lines=[]; self.pos=0
    def emit(self, off, text):
        self.lines.append('%5d %s' % (self.base+off, text))
    def run(self, start, end, indent=''):
        sc=self.sc; pos=start
        while pos<end:
            s=pos; ac=sc[pos]; pos+=1
            name=OP.get(ac, 'op_%02x'%ac)
            if ac in SIMPLE:
                self.emit(s, indent+name)
                if ac==0x00: break
                continue
            if pos+2>end:
                self.emit(s, indent+'<?truncated op_%02x>'%ac); break
            ln=struct.unpack('<H', sc[pos:pos+2])[0]; pos+=2
            arg=sc[pos:pos+ln]; pos+=ln
            if ac==0x8E:
                # DefineFunction2: 头部在 len 字段后；code_length 之后紧跟函数体（不计入文件 len 字段）
                p=pos-ln
                z=sc.find(b'\x00',p); fname=sc[p:z].decode('utf-8','replace'); p=z+1
                nparams=struct.unpack('<H',sc[p:p+2])[0]; p+=2
                nregs=sc[p]; p+=1
                flags=struct.unpack('<H',sc[p:p+2])[0]; p+=2
                plist=[]
                for _ in range(nparams):
                    preg=sc[p]; p+=1
                    z=sc.find(b'\x00',p); pn=sc[p:z].decode('utf-8','replace'); p=z+1
                    plist.append('%s->reg%d'%(pn,preg))
                code_len=struct.unpack('<H',sc[p:p+2])[0]; p+=2
                body_start=p; body_end=p+code_len
                self.emit(s, indent+'defineFunction2 "%s" params=[%s] regs=%d flags=%04x body=%d..%d'%(fname,', '.join(plist),nregs,flags,body_start,body_end))
                try:
                    self.run(body_start, min(body_end, len(sc)), indent+'    ')
                except Exception as e:
                    self.emit(s, indent+'  <<ERR %s body %d..%d>>'%(e,body_start,body_end))
                pos=body_end
                continue
            if ac==0x96:
                self.emit(s, indent+'push  '+parse_push(arg,self.pool))
            elif ac==0x99:
                self.emit(s, indent+'jump  -> %d' % (self.base+pos+struct.unpack('<h',arg[:2])[0]))
            elif ac==0x9D:
                self.emit(s, indent+'if    -> %d' % (self.base+pos+struct.unpack('<h',arg[:2])[0]))
            elif ac==0x88:
                cnt=struct.unpack('<H',arg[:2])[0]
                parts=arg[2:].split(b'\x00')
                self.pool=[]
                for b in parts[:cnt]:
                    try: self.pool.append(b.decode('utf-8'))
                    except: self.pool.append(b.decode('gbk','replace'))
                self.emit(s, indent+'constantPool(%d)'%cnt)
            elif ac==0x87:
                self.emit(s, indent+'storeReg %d'%(arg[0] if arg else 0))
            elif ac==0x81:
                self.emit(s, indent+'gotoFrame %d'%struct.unpack('<H',arg[:2])[0])
            elif ac==0x8C:
                z=arg.find(b'\x00'); self.emit(s, indent+'gotoLabel "%s"'%arg[:z].decode('utf-8','replace'))
            elif ac==0x83:
                self.emit(s, indent+'getUrl  %r'%arg)
            else:
                self.emit(s, indent+'%s  %s'%(name, arg[:24].hex()))
        return

def decomp(path):
    raw=open(path,'rb').read()
    return zlib.decompress(raw[8:]) if raw[:3]==b'CWS' else raw[8:]

def find_script(data, off):
    pos=(lambda d:((5+4*(d[0]>>3)+7)//8+4))(data)
    while pos<len(data)-1:
        cl=struct.unpack('<H',data[pos:pos+2])[0]; pos+=2
        code=cl>>6; ln=cl&0x3f
        if ln==0x3f: ln=struct.unpack('<I',data[pos:pos+4])[0]; pos+=4
        bs=pos; pos+=ln
        if code==0: return None
        if code in (12,59) and bs==off:
            return data[bs+2:bs+ln] if code==59 else data[bs:bs+ln]
    return None

if __name__=='__main__':
    path,off,out=sys.argv[1],int(sys.argv[2]),sys.argv[3]
    sc=find_script(decomp(path),off)
    d=Dis(sc,0); d.run(0,len(sc))
    open(out,'w',encoding='utf-8').write('\n'.join(d.lines))
    print('lines',len(d.lines),'pool',len(d.pool),'->',out)
