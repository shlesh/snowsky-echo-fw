import struct,os; from unicorn import *; from unicorn.arm_const import *
"""Run the ECHO's own filesystem code (core 1, module 0) against a card image file."""
BASE=0x03050000
class Core1:
    """resident core-1 code (module 0) with the block device replaced by a card image"""
    def __init__(s,img,card):
        d=open(img,'rb').read(); uc=s.uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS); uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M3)
        uc.mem_map(0x03000000,0x200000); uc.mem_map(0,0x100000); uc.mem_map(0x01000000,0x100000); uc.mem_map(0x40000000,0x200000); uc.mem_map(0x60000000,0x200000); uc.mem_map(0xE0000000,0x100000); uc.mem_map(0x00F00000,0x1000)
        g=struct.unpack_from('<8I',d,0x208)
        uc.mem_write(g[1],d[g[0]-BASE+0x200:][:g[2]]); uc.mem_write(g[4],d[g[3]-BASE+0x200:][:g[5]]); s.g=g
        s.fd=os.open(card,os.O_RDONLY); s.size=os.fstat(s.fd).st_size//512; s.reads=[]; s.hi=0
        def ret(v): uc.reg_write(UC_ARM_REG_R0,v&0xffffffff); uc.reg_write(UC_ARM_REG_PC,uc.reg_read(UC_ARM_REG_LR))
        def rd(uc,a,n,u):
            _,lba,cnt,buf=[uc.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)]
            s.reads.append((lba,cnt)); 
            if lba+cnt>s.size: return ret(0xffffffff)
            s.hi=max(s.hi,lba); uc.mem_write(buf,os.pread(s.fd,cnt*512,lba*512).ljust(cnt*512,b'\0')); ret(0)
        s.hk={0x30692be:rd,0x306939c:lambda *a:ret(0),0x30693be:lambda *a:ret(1),0x30693e0:lambda *a:ret(0),0x3069372:lambda *a:ret(min(s.size,0xffffffff)),0x3068096:lambda *a:ret(0),0x30680ee:lambda *a:ret(0),0x306ef28:lambda *a:ret(0),0x3061880:lambda *a:ret(0),0x30695b0:lambda *a:ret(0x30002)}
        for k,f in s.hk.items(): uc.hook_add(UC_HOOK_CODE,f,begin=k,end=k+1)
    def call(s,fn,*a,sp=0x031f0000,n=30_000_000):
        uc=s.uc
        for r,v in zip((UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3),a): uc.reg_write(r,v&0xffffffff)
        sp-=64
        for i,v in enumerate(a[4:]): uc.mem_write(sp+4*i,struct.pack('<I',v))
        uc.reg_write(UC_ARM_REG_SP,sp); uc.reg_write(UC_ARM_REG_LR,0x00F00001); uc.emu_start(fn|1,0x00F00000,timeout=30_000_000); 
        assert uc.reg_read(UC_ARM_REG_PC)==0x00F00000,hex(uc.reg_read(UC_ARM_REG_PC)); return uc.reg_read(UC_ARM_REG_R0)
    def r32(s,a): return struct.unpack('<I',s.uc.mem_read(a,4))[0]
    def r16(s,a): return struct.unpack('<H',s.uc.mem_read(a,2))[0]
    def mount(s):
        s.uc.mem_write(0x307bfd1,b'\x03'); s.uc.mem_write(0x307bfd8,struct.pack('<I',0x30002)); r=s.call(0x30579c4)
        b=0x307bfdc; return dict(ret=r if r<9 else r-(1<<32),type={0:'FAT12',1:'FAT16',2:'FAT32',3:'exFAT'}.get(s.uc.mem_read(0x307bfd0,1)[0]),bps=s.r32(b),spc=s.r32(b+4),spc_shift=s.r16(0x307bfd2),root=s.r32(b+0xd),clusters=s.r32(b+0x1b),data_start=s.r32(b+0x1f),fat_start=s.r32(b+0x2b),total=s.r32(b+0x27))
