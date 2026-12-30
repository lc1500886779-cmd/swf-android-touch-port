import sys, struct
sys.path.insert(0,'work')
import patch_v29b as P
def check(name, sc):
    starts, branches = P.scan_script(sc)
    ss=sorted(starts)
    nexti={ss[i]: ss[i+1] if i+1<len(ss) else None for i in range(len(ss))}
    bset={s:t for (s,op,t) in branches}
    states={0:[]}; q=[0]; errs=[]
    while q:
        s=q.pop(0)
        if s>=len(sc): continue
        stack=list(states[s]); ac=sc[s]
        def pop(n):
            for _ in range(n): stack.pop()
        if ac==0x96:
            ln=struct.unpack('<H',sc[s+1:s+3])[0]; pl=sc[s+3:s+3+ln]; i=0
            while i<len(pl):
                t=pl[i]; i+=1
                if t==0: e=pl.index(b'\x00',i); stack.append('s'); i=e+1
                elif t==7: stack.append(struct.unpack('<i',pl[i:i+4])[0]); i+=4
                elif t in (4,5,8): stack.append('x'); i+=1
                elif t==9: stack.append('x'); i+=2
                elif t==6: stack.append(0); i+=8
                elif t==1: stack.append(0); i+=4
                else: stack.append('u')
        elif ac==0x4e: pop(2); stack.append('v')
        elif ac==0x4f: pop(3)
        elif ac==0x17: pop(1)
        elif ac in (0x47,0x48,0x49): pop(2); stack.append('v')
        elif ac==0x30: stack[-1]='v'
        elif ac==0x8e: stack.append('fn')
        elif ac==0x42:
            n=stack.pop(); pop(n); stack.append('arr')
        elif ac==0x40:
            pop(1); n=stack.pop(); pop(n); stack.append('obj')
        elif ac==0x52:
            pop(2); n=stack.pop(); pop(n); stack.append('ret')
        elif ac==0x3d:
            pop(1); n=stack.pop(); pop(n); stack.append('ret')
        if ac in (0x3e,0x00):
            if stack: errs.append(('RET nonempty at %d'%s, stack))
            continue
        if ac==0x99: succ=[bset[s]]
        elif ac==0x9d: pop(1); succ=[nexti[s], bset[s]]
        elif ac==0x8e:
            qq=s+3; z=sc.index(b'\x00',qq); qq=z+1
            np=struct.unpack('<H',sc[qq:qq+2])[0]; qq+=5
            for _ in range(np): qq+=1; z=sc.index(b'\x00',qq); qq=z+1
            cs=struct.unpack('<H',sc[qq:qq+2])[0]; qq+=2
            succ=[qq+cs]
        else: succ=[nexti[s]]
        for ns in succ:
            if ns is None or ns>len(sc): continue
            if ns not in states:
                states[ns]=list(stack); q.append(ns)
            elif len(states[ns])!=len(stack):
                errs.append(('mismatch at %d: %d vs %d'%(ns,len(states[ns]),len(stack))))
    print(name,'states',len(states),'errors',errs[:5])
    assert not errs
check('NEWBLK',P.build_newblock())
check('CONV',P.build_conv())
check('shopGo',P.build_shopGo())
check('showShop',P.build_showShop())
