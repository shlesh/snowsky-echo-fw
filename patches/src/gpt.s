 .syntax unified
 .cpu cortex-m3
 .thumb
 .org 0
cave:
 ldr.w r4,[sp,#0x1c6]
 ldrb.w r0,[sp,#0x1c2]
 cmp r0,#0xee
 bne out
 mov r7,lr
 movs r0,#2
 mov r1,sp
 bl cave-0x3057f80+0x3057400
 ldr r2,=0xEBD0A0A2
 mov r1,sp
 movs r0,#4
1: ldr r3,[r1]
 cmp r3,r2
 beq 2f
 adds r1,#128
 subs r0,#1
 bne 1b
 bx r7
2: ldr r4,[r1,#0x20]
 bx r7
out: bx lr
 .ltorg
