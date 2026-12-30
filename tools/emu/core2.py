"""Run one of the ECHO's codec modules (stock or patched) under Unicorn, with core 1 simulated.

Core2  = the decoder core: memory, mailbox, interrupts, a clock that advances with executed code.
Player = the other core: answers file reads (with any delay you like) and asks for audio blocks.
Used by playtest.py. Not emulated: the hardware LPC unit (the module's own software path is used
instead) and the MP3/AAC/WMA hardware at 0x6001080c / 0x60050800, so those codecs do not run."""
import ctypes,heapq,os,struct,subprocess
from unicorn import *
from unicorn.arm_const import *
BASE=0x03050000
HERE=os.path.dirname(os.path.abspath(__file__))
def _helper():   # tiny C block counter; a Python hook per block is far too slow
    so=os.path.join(HERE,'blockcount.so'); src=os.path.join(HERE,'blockcount.c')
    if not os.path.exists(so) or os.path.getmtime(so)<os.path.getmtime(src):
        subprocess.run(['cc','-O2','-shared','-fPIC','-o',so,src],check=True)
    return so
class Core2:
    def __init__(s,img,module,clock_mhz=None,cpi=1.4):
        d=open(img,'rb').read(); s.d=d
        g=struct.unpack_from('<8I',d,0x208+module*32); s.g=g
        code=d[g[0]-BASE+0x200:][:g[2]]; data=d[g[3]-BASE+0x200:][:g[5]]
        uc=s.uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS); uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M3)
        s.pram=ctypes.create_string_buffer(0x20000+4096); a=(ctypes.addressof(s.pram)+4095)&~4095
        uc.mem_map_ptr(0,0x20000,UC_PROT_ALL,a); uc.mem_map_ptr(0x01000000,0x20000,UC_PROT_ALL,a)
        uc.mem_map(0x01020000,0x40000); uc.mem_map(0x01060000,0x20000); uc.mem_map(0x40000000,0x200000)
        uc.mem_map(0xE0000000,0x100000); uc.mem_map(0x00F00000,0x1000)
        uc.mem_write(0x01000000,code); uc.mem_write(0x01020000,data)
        uc.mem_write(0x400b007c,struct.pack('<I',2))
        s.freq=struct.unpack_from('<I',data,0x20)[0]
        clock_mhz=clock_mhz or 200
        if clock_mhz: s.freq=int(clock_mhz*1e6); uc.mem_write(0x01020020,struct.pack('<2I',s.freq,s.freq))
        s.ns_per_ins=cpi*1e9/s.freq
        s.t=0.0; s.ev=[]; s.pend=[]; s.seq=0; s.log=[]; s.b2a={}
        uc.hook_add(UC_HOOK_MEM_WRITE,s._mbox,begin=0x40110030,end=0x4011004f)
        s.sys=None; s.stopreq=False; s.wfi=0
        s.insn=0
        s.it=set(); s._scan_it(code)
        uc.reg_write(UC_ARM_REG_SP,struct.unpack_from('<I',code,0)[0])
        s.pc=struct.unpack_from('<I',code,4)[0]|1
        s.newmsgs=[]
        L=ctypes.CDLL(_helper())
        class SS(ctypes.Structure): _fields_=[('bytes',ctypes.c_uint64),('limit',ctypes.c_uint64),('stop',ctypes.c_void_p)]
        from unicorn.unicorn_py3 import unicorn as U
        lib=U.uclib
        s.ss=SS(0,1<<62,ctypes.cast(lib.uc_emu_stop,ctypes.c_void_p).value); s._L=L
        h=ctypes.c_size_t(); 
        r=lib.uc_hook_add(uc._uch,ctypes.byref(h),UC_HOOK_BLOCK,ctypes.cast(L.blk,ctypes.c_void_p),ctypes.byref(s.ss),ctypes.c_uint64(1),ctypes.c_uint64(0))
        assert r==0,r
        s.ns_per_byte=s.ns_per_ins/2.7
        if module==78:
            for w in (0x01003020,0x3020): uc.hook_add(UC_HOOK_CODE,s._lpc,begin=w,end=w+1)
        for w in s._window(code): uc.hook_add(UC_HOOK_CODE,s._win,begin=w,end=w+1)
    def _window(s,code):   # address right after the main loop re-enables interrupts following WFI
        from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB,CS_MODE_MCLASS
        md=Cs(CS_ARCH_ARM,CS_MODE_THUMB|CS_MODE_MCLASS); md.skipdata=True
        wf={0x01000000+k for k in range(0,len(code)-3,2) if code[k:k+4]==b'\x30\xbf\x70\x47'}
        L=list(md.disasm(code,0x01000000)); out=[]
        for i,x in enumerate(L):
            if x.mnemonic.startswith('bl') and x.op_str.startswith('#') and int(x.op_str[1:],16) in wf:
                j=i+1
                while not L[j].mnemonic.startswith('bl'): j+=1
                out+=[L[j+1].address,L[j+1].address&0x1ffff]
        assert out,'no WFI window found'
        return out
    def _win(s,uc,addr,size,u):   # main loop just re-enabled interrupts after WFI: deliver pending ones here
        if s.pend and not s.inwin: s.inwin=True; s.winstop=True; uc.emu_stop()
        else: s.inwin=False
    inwin=False; winstop=False
    def _lpc(s,uc,addr,size,u): s.lpc_hits=getattr(s,'lpc_hits',0)+1; uc.reg_write(UC_ARM_REG_PC,(addr-0x1e)|1)  # accelerator absent: take the module's own software LPC
    def _scan_it(s,code):
        from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB,CS_MODE_MCLASS
        md=Cs(CS_ARCH_ARM,CS_MODE_THUMB|CS_MODE_MCLASS); md.skipdata=True
        left=0
        for x in md.disasm(code,0):
            if left: s.it.add(x.address); left-=1
            if x.mnemonic.startswith('it') : left=len(x.mnemonic)-1
    def _mbox(s,uc,acc,addr,size,val,u):
        s.b2a[addr]=val
        if addr in(0x40110034,0x4011003c,0x40110044):
            s.newmsgs.append(((addr-0x40110034)//8,s.b2a.get(addr-4,0),val)); uc.emu_stop()
    def r32(s,a): return struct.unpack('<I',s.uc.mem_read(a,4))[0]
    def w32(s,a,v): s.uc.mem_write(a,struct.pack('<I',v&0xffffffff))
    def at(s,dt_ns,fn): s.seq+=1; heapq.heappush(s.ev,(s.t+dt_ns,s.seq,fn))
    def a2b(s,ch,cmd,data):
        """core1 -> core2 mailbox write + interrupt on channel ch"""
        s.pend.append((ch,cmd,data))
    def _irq(s):
        ch,cmd,data=s.pend.pop(0)
        s.w32(0x40110008+ch*8,cmd); s.w32(0x4011000c+ch*8,data)
        uc=s.uc; ctx=uc.context_save(); pc=uc.reg_read(UC_ARM_REG_PC)
        uc.reg_write(UC_ARM_REG_LR,0x00F00001); sp=uc.reg_read(UC_ARM_REG_SP); uc.reg_write(UC_ARM_REG_SP,(sp-0x100)&~7)
        uc.reg_write(UC_ARM_REG_XPSR,0x01000000)
        uc.emu_start(s.r32(s.r32(0xE000ED08)+(0x19+ch)*4)|1,0x00F00000); uc.context_restore(ctx)
    SLICE=4000
    def run_until(s,cond,max_ms):
        end=s.t+max_ms*1e6; uc=s.uc
        while not cond():
            if s.t>end: return False
            while s.ev and s.ev[0][0]<=s.t: heapq.heappop(s.ev)[2]()
            if cond(): return True   # an event may satisfy the caller; do not run (and jump time) past it
            if s.pend:
                if not uc.reg_read(UC_ARM_REG_PRIMASK): s._irq()
            s.w32(0x40110000+0x8,s.r32(0x40110008))
            b0=s.ss.bytes; s.ss.limit=b0+s.SLICE; uc.emu_start(s.pc,0x00F00000); s.ss.limit=1<<62; used=s.ss.bytes-b0
            pc=uc.reg_read(UC_ARM_REG_PC)
            s.pc=pc|1
            op=bytes(uc.mem_read(pc-2,2)) if pc>=2 else b''
            s.t+=used*s.ns_per_byte
            ws,s.winstop=s.winstop,False
            if used<s.SLICE and not s.newmsgs and not ws:   # stopped early with no mailbox write: WFI
                s.wfi+=1
                if not s.pend:
                    if s.ev: s.t=max(s.t,s.ev[0][0])
                    elif cond(): return True
                    else: s.stuck=True; return False
            m,s.newmsgs=s.newmsgs,[]
            for x in m: s.sys(*x)
        return True

class Player:
    """simulated core 1: file service + playback loop as in the firmware/SDK"""
    def __init__(s,img,path,codec=6,module=78,lat=lambda i,t:0.3e6,verbose=False,clock=None,paced=True,cpi=1.4):
        s.c=Core2(img,module,clock,cpi); s.c.sys=s.msg; s.f=open(path,'rb').read(); s.hp={}; s.lat=lat; s.v=verbose
        s.codec=codec; s.reads=0; s.busy_until=0; s.state='boot'; s.out=[]; s.mb=0; s.err=None; s.overlap=0; s.inflight=0; s.paced=paced
        s.started=False; s.dec=None; s.under=0; s.maxread=0
    def msg(s,ch,cmd,data):
        c=s.c
        if s.v: print('%.3fms B2A ch%d cmd %#x data %#x'%(c.t/1e6,ch,cmd,data))
        if ch==0:
            if cmd==1: s.started=True
            return
        if ch==2:
            if cmd==0x66: s.state='opened'; return
            if cmd==0x6b:
                if s.inflight: s.overlap+=1
                s.inflight+=1; i=s.reads; s.reads+=1
                dt=s.lat(i,c.t); start=max(c.t,s.busy_until); fin=start+dt; s.busy_until=fin
                def go(p=data):   # core 1 ISR: FileRead(param->pData,param->NumBytes); NumBytes=offset
                    buf,n=c.r32(p),c.r32(p+4); h=c.r32(p+8)&0xff; q=s.hp.get(h,0); b=s.f[q:q+n]; s.hp[h]=q+len(b)
                    if b: c.uc.mem_write(buf,b)
                    c.w32(p+4,s.hp[h]); s.inflight-=1; c.a2b(2,0x6c,len(b))
                c.at(fin-c.t,go)
            elif cmd==0x69:
                def go(p=data):
                    off=struct.unpack('<i',c.uc.mem_read(p,4))[0]; wh=c.r32(p+4)&0xff; h=c.r32(p+8)&0xff if (c.r32(p+4)>>8)==0 else 0; h=c.uc.mem_read(p+8,1)[0]; q=s.hp.get(h,0)
                    np=off if wh==0 else q+off if wh==1 else len(s.f)+off
                    s.hp[h]=max(0,min(np,len(s.f))); c.w32(p,s.hp[h]); c.a2b(2,0x6a,0)
                fin=max(c.t,s.busy_until)+0.1e6; s.busy_until=fin; c.at(fin-c.t,go)
            elif cmd==0x73: c.at(1e5,lambda:c.a2b(2,0x74,1))
            return
        if ch==1:
            if cmd==3: s.mb=data; s.state='codec_ok'
            elif cmd==2: s.state='codec_err'
            elif cmd==5: s.dec='ok'
            elif cmd==6: s.dec='end'
            elif cmd==12: s.state='seek_done'
            elif cmd==14: s.state='closed'
    def boot(s):
        c=s.c
        if not c.run_until(lambda:s.started,200): return False
        H=0x01055000
        c.uc.mem_write(H,struct.pack('<4B5I',1,2,3,0,len(s.f),0,0,0,s.codec))
        c.a2b(2,0x65,H)
        if not c.run_until(lambda:s.state=='opened',4000): s.err='file open timeout'; return False
        c.a2b(1,1,0)
        if not c.run_until(lambda:s.state in('codec_ok','codec_err'),20000) or s.state=='codec_err': s.err='codec open '+s.state; return False
        m=s.mb; s.info=dict(rate=c.r32(m+0x10),ch=c.r32(m+0x14),bps=c.r32(m+0xc),kbps=c.r32(m+8)//1000,total_ms=c.r32(m+4)); return True
    def play(s,maxsec=1e9,after=None):
        c=s.c; m=s.mb; nextt=c.t; played=0; fb=dict(b=0); bp={16:2,24:3,32:4}.get(s.info['bps'],3)
        dtmax=0
        while True:
            s.dec=None; t0=c.t; c.a2b(1,4,0)
            if not c.run_until(lambda:s.dec,8000): s.err='decode hang'; break
            if s.dec=='end': break
            p,n=c.r32(m+0x1c),c.r32(m+0x20); s.out.append(bytes(c.uc.mem_read(p,n*bp*s.info['ch']))); played+=n
            dur=n/s.info['rate']*1e9; dt=c.t-t0; dtmax=max(dtmax,dt/dur)
            if dt>dur: s.under+=1
            if played/s.info['rate']>maxsec: break
            if s.paced and t0+dur>c.t:
                tgt=t0+dur; flag=[]; c.at(tgt-c.t,lambda:flag.append(1)); c.run_until(lambda:flag,1000)
        s.load=dtmax
        return b''.join(s.out)
