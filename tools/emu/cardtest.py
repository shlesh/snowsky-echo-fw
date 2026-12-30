#!/usr/bin/env python3
"""Make a virtual SD card, put files near its end, and open/read/seek them with the firmware's own code.

  cardtest.py FW.IMG WORKDIR GB exfat|fat CLUSTER_KB [mbr|gpt|mac]     e.g.  FW.IMG /tmp/cards 1000 exfat 256

The card file is sparse (tens of MB on disk, even for 2 TB) and is deleted afterwards.
"mac" = GPT with an EFI partition first. Needs unicorn, exfatprogs, dosfstools, gdisk; Linux only."""
import os, random, struct, subprocess, sys
from core1 import Core1
def part(path,gb,typ,gpt=False):
    n=gb*10**9//512; open(path,'wb').truncate(n*512); st=32768
    if gpt: subprocess.run(['sgdisk','-a','1']+(['-n','1:40:32767','-t','1:ef00','-n','2:%d:0'%st,'-t','2:0700'] if gpt=='mac' else ['-n','1:%d:0'%st,'-t','1:0700'])+[path],check=True,capture_output=True)
    else:
        f=open(path,'r+b'); m=bytearray(512); m[0x1be:0x1ce]=struct.pack('<B3sB3sII',0,b'\x20\x21\0',typ,b'\xfe\xff\xff',st,min(n-st,0xffffffff)); m[510:]=b'\x55\xaa'; f.write(m); f.close()
    return st,n-st
def mk(path,gb,fs,clus,gpt=False):
    st,n=part(path,gb,7 if fs=='exfat' else 0xc,gpt); t=path+'.p'; open(t,'wb').truncate(n*512)
    if fs=='exfat': subprocess.run(['mkfs.exfat','-c',str(clus)+'K',t],check=True,capture_output=True)
    else: subprocess.run(['mkfs.fat','-F32','-s',str(clus*2),t],check=True,capture_output=True)
    # copy only allocated extents
    a=os.open(t,os.O_RDONLY); b=os.open(path,os.O_RDWR); p=0
    while True:
        try: s=os.lseek(a,p,os.SEEK_DATA)
        except OSError: break
        e=os.lseek(a,s,os.SEEK_HOLE); p=s
        while p<e:
            d=os.pread(a,min(1<<20,e-p),p); os.pwrite(b,d,st*512+p); p+=len(d)
    os.close(a); os.close(b); os.unlink(t)
def data(seed,n): return random.Random(seed).randbytes(n)
def put(path,m):
    fd=os.open(path,os.O_RDWR); N=3_000_000; cb=m['spc']*512; st=32768
    need=(N+cb-1)//cb; last=m['clusters']+1; ds=m['data_start']; ds=ds if ds>st else ds+st
    ex=m['type']=='exFAT'; fat=m['fat_start'] if ex else None
    if not ex:
        b=os.pread(fd,512,st*512); fat=st+struct.unpack_from('<H',b,14)[0]
    w=lambda c,o,x: os.pwrite(fd,x,(ds+(c-2)*m['spc'])*512+o)
    setf=lambda c,v: os.pwrite(fd,struct.pack('<I',v),fat*512+c*4)
    files={}; ents=b''
    for i,(nm,frag) in enumerate((('CONTIG',0),('FRAG',1))):
        step=2 if frag else 1; first=last-need*4*(i+1); cl=[first+k*step for k in range(need)]; d=data(i,N)
        for k,c in enumerate(cl):
            w(c,0,d[k*cb:(k+1)*cb]); setf(c,cl[k+1] if k+1<need else (0xffffffff if ex else 0x0fffffff))
        files[nm]=(d,cl)
        if ex:
            u=(nm+'.BIN').encode('utf-16le'); n=len(u)//2
            e=bytearray(96); e[0]=0x85; e[1]=2; e[4]=0x20; e[32]=0xc0; e[33]=1 if frag else 3; e[35]=n
            struct.pack_into('<Q',e,40,N); struct.pack_into('<I',e,52,first); struct.pack_into('<Q',e,56,N); e[64]=0xc1; e[66:66+len(u)]=u
            s=0
            for j,x in enumerate(e):
                if j not in(2,3): s=((s<<15)|(s>>1))+x&0xffff
            struct.pack_into('<H',e,2,s); ents+=bytes(e)
        else: ents+=struct.pack('<11sBBBHHHHHHHI',nm.ljust(8).encode()+b'BIN',0x20,0,0,0,0,0,first>>16,0,0,first&0xffff,N)
    r=m['root']; off=(ds+(r-2)*m['spc'])*512; cur=os.pread(fd,4096,off); o=0
    while cur[o] and cur[o+4+28:o+36]!=b'' and not cur[o:o+32]==bytes(32) and not (ex and cur[o]==0x85) and not (not ex and cur[o:o+6]==b'CONTIG'): o+=32
    os.pwrite(fd,ents,off+o); os.close(fd); return files
def test(img,path):
    c=Core1(img,path); m=c.mount(); files=put(path,m); c=Core1(img,path); m=c.mount(); r=[]
    for nm,(d,cl) in files.items():
        name=(nm+'.BIN') if m['type']=='exFAT' else nm.ljust(8)+'BIN'
        c.uc.mem_write(0x031f8000,b'\\\0'); c.uc.mem_write(0x031f8100,name.encode()+b'\0'); c.uc.mem_write(0x031f8200,b'R\0\0\0')
        h=c.call(0x3058f8a,0x031f8000,0x031f8100,0x031f8200)
        if h>7: r.append(nm+' OPEN FAILED'); continue
        ok=0; rr=random.Random(5)
        for k in range(60):
            n=rr.choice((8192,4096,777,16384,32768)); o=rr.randrange(0,len(d)-n); o&=~3 if k%2 else ~511
            c.call(0x3059762,o,0,h); g=c.call(0x305926a,0x031c0000,n,h); ok+= g==n and bytes(c.uc.mem_read(0x031c0000,n))==d[o:o+n]
        c.call(0x3059762,0,0,h); seq=True; p=0
        while p<len(d):
            n=min(8192,len(d)-p); c.call(0x305926a,0x031c0000,n,h); seq&=bytes(c.uc.mem_read(0x031c0000,n))==d[p:p+n]; p+=n
        r.append('%s size ok=%s random %d/60 sequential %s'%(nm,1,ok,'OK' if seq else 'BAD'))
    print('%-9s %s spc=%d  highest sector read %.1f GB | %s'%(os.path.basename(path)[:-4],m['type'],m['spc'],c.hi*512/1e9,' | '.join(r)),flush=True)
if __name__=='__main__':
    if len(sys.argv) not in (6,7): sys.exit(__doc__)
    img,wd,gb,fs,cl=sys.argv[1:6]; g=sys.argv[6] if len(sys.argv)>6 else 'mbr'; os.makedirs(wd,exist_ok=True)
    path=os.path.join(wd,'%s%s%s.img'%(fs,gb,g)); mk(path,int(gb),fs,int(cl),0 if g=='mbr' else g)
    try:
        m=Core1(img,path).mount()
        if m['clusters']<65525: sys.exit('FAIL %s: not mounted correctly: %s'%(os.path.basename(path),m))
        test(img,path)
    finally: os.unlink(path)
