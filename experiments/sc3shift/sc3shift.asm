; SC3 のずらし表示の試作(32KB ROM、turbo R / MSX2+)
;   1〜5 キー: 表示方法   スペース: 絵の切り替え
;   1 今の SC3 / 2 縦ずらし / 3 斜めずらし / 4 斜め(ちらつき控えめ)/ 5 縦ずらしを走査線ごとに入れ替え
; VRAM: 0000h〜 パターン 2KB × 14(絵 2 種 × 7 枚)、7000h ネームテーブル(32 行分)

CHGMOD	equ	005Fh
WRTVDP	equ	0047h
SNSMAT	equ	0141h
CHGCPU	equ	0180h
ENASLT	equ	0024h
RSLREG	equ	0138h
RG8SAV	equ	0FFE7h
CLIKSW	equ	0F3DBh

LINEDLY	equ	22		; モード 5: VR = 0 から最初の書き込みまでの nop(未調整。モード 5 はまだ正しく動かない)

v_mode	equ	0E000h		; 0〜4(確認用のスクリプトも読む)
v_pic	equ	0E001h		; 0〜1
v_phase	equ	0E002h
v_space	equ	0E003h

	org	4000h
	db	"AB"
	dw	start
	ds	12

start:	di
	ld	sp, 0F380h
	; ページ 2 も自分のスロットにする
	call	RSLREG
	rrca
	rrca
	and	3
	ld	c, a
	ld	b, 0
	ld	hl, 0FCC1h
	add	hl, bc
	ld	a, (hl)
	and	80h
	or	c
	ld	c, a
	inc	hl
	inc	hl
	inc	hl
	inc	hl
	ld	a, (hl)
	and	0Ch
	or	c
	ld	h, 80h
	call	ENASLT
	; 走査線の時間を命令の長さで合わせるので Z80 で動かす
	ld	a, (002Dh)
	cp	3
	ld	a, 80h
	call	nc, CHGCPU
	xor	a
	ld	(CLIKSW), a
	ld	(v_mode), a
	ld	(v_pic), a
	ld	(v_phase), a
	ld	(v_space), a

	ld	a, 3
	call	CHGMOD
	ld	a, (RG8SAV)
	or	22h			; スプライトを消す、色 0 もパレットの色にする
	ld	b, a
	ld	c, 8
	call	WRTVDP
	ld	bc, 0007h		; 縁は色 0(黒)
	call	WRTVDP
	ld	bc, 1C02h		; ネームテーブル 7000h
	call	WRTVDP

	; SC3 では書き込み番地の繰り上がりが R#14 へ伝わらないので、2KB ごとに番地を置き直す
	ld	hl, pages
	ld	de, 0
wp:	ex	de, hl
	call	setwr
	ex	de, hl
	ld	bc, 0098h
	ld	a, 8
wp1:	otir
	dec	a
	jr	nz, wp1
	ld	a, d
	add	a, 8
	ld	d, a
	cp	70h
	jr	nz, wp

	; ネームテーブル: 名前 = (行 / 4) × 32 + 列。R#23 で 192 行目より下が見えるので 32 行分
	ld	hl, 7000h
	call	setwr
nt:	ld	a, h			; 行 / 4 × 32 = 番地の bit9〜7 を bit7〜5 へ
	and	3
	rrca
	rrca
	ld	b, a			; bit7,6 = h の bit1,0
	ld	a, l
	and	80h
	rrca
	rrca
	or	b
	ld	b, a
	ld	a, l
	and	1Fh
	or	b
	out	(98h), a
	inc	hl
	ld	a, h
	cp	74h
	jr	nz, nt

	call	setpal
	ei

	jr	loop

; ---- VRAM の書き込み番地を HL にする(64KB まで)----
setwr:	ld	a, h
	rlca
	rlca
	and	3
	out	(99h), a
	ld	a, 80h + 14
	out	(99h), a
	ld	a, l
	out	(99h), a
	ld	a, h
	and	3Fh
	or	40h
	out	(99h), a
	ret

; ---- 1 フレームに 1 回 ----
loop:	halt
	di
	ld	a, (v_phase)
	xor	1
	ld	(v_phase), a
	; 表: モード × 8 + 相 × 4 → ページ, R#23, R#27, R#25
	ld	b, a
	ld	a, (v_mode)
	add	a, a
	or	b
	add	a, a
	add	a, a
	ld	e, a
	ld	d, 0
	ld	hl, modetab
	add	hl, de
	ld	a, (v_pic)
	or	a
	ld	a, (hl)
	jr	z, pg0
	add	a, 7
pg0:	out	(99h), a
	ld	a, 80h + 4
	out	(99h), a
	inc	hl
	ld	a, (hl)
	out	(99h), a
	ld	a, 80h + 23
	out	(99h), a
	inc	hl
	ld	a, (hl)
	out	(99h), a
	ld	a, 80h + 27
	out	(99h), a
	inc	hl
	ld	a, (hl)
	out	(99h), a
	ld	a, 80h + 25
	out	(99h), a

	ld	a, (v_mode)
	cp	4
	call	z, lines
	call	keys
	ei
	jr	loop

modetab:
	db	0, 0, 0, 0,	0, 0, 0, 0
	db	1, 0, 0, 0,	2, 2, 0, 0
	db	3, 0, 0, 2,	4, 2, 2, 2
	db	5, 0, 0, 2,	6, 2, 2, 2
	db	1, 0, 0, 0,	2, 2, 0, 0

; ---- 走査線ごとに相を入れ替える(1 走査線 = 228 クロック)----
; 相 0 のフレームは 偶数行 A・奇数行 B、相 1 のフレームはその逆
lines:	ld	a, 2
	out	(99h), a
	ld	a, 80h + 15
	out	(99h), a
	ld	a, (v_pic)
	or	a
	ld	hl, 0102h		; H = A のページ、L = B のページ
	jr	z, li1
	ld	hl, 0809h
li1:	ld	de, 8497h		; R#4、R#23
	ld	bc, 6099h		; 96 回 × 2 行
	ld	a, (v_phase)
	or	a
	jr	z, li2
	ld	a, h
	ld	h, l
	ld	l, a
	ld	a, 2
li2:	ex	af, af'
li3:	in	a, (99h)		; 垂直帰線の終わり(VR = 0)を待つ
	and	40h
	jr	nz, li3
	ex	af, af'
	ds	LINEDLY			; 右の縁に合わせる(nop)
li4:	out	(c), h
	out	(c), d
	out	(c), a
	out	(c), e
	xor	2
	cp	0
	cp	0
	cp	0
	ds	28
	out	(c), l
	out	(c), d
	out	(c), a
	out	(c), e
	xor	2
	ds	30
	djnz	li4
	xor	a
	out	(99h), a
	ld	a, 80h + 15
	out	(99h), a
	ret

; ---- キー ----
keys:	xor	a
	call	SNSMAT
	cpl
	rrca				; bit0 = '1'
	ld	b, 0
k1:	rrca
	jr	c, k2
	inc	b
	push	af
	ld	a, b
	cp	5
	jr	z, k3
	pop	af
	jr	k1
k2:	ld	a, b
	ld	(v_mode), a
	jr	k4
k3:	pop	af
k4:	ld	a, 8
	call	SNSMAT
	and	1
	ld	hl, v_space
	cp	(hl)
	ld	(hl), a
	ret	z
	or	a
	ret	nz			; 押した瞬間だけ
	ld	a, (v_pic)
	xor	1
	ld	(v_pic), a

setpal:	xor	a
	out	(99h), a
	ld	a, 80h + 16
	out	(99h), a
	ld	hl, pals
	ld	a, (v_pic)
	or	a
	jr	z, sp1
	ld	hl, pals + 32
sp1:	ld	bc, 209Ah
	otir
	ret

pals:	incbin	"pal.bin"
pages:	incbin	"pages.bin"
rom_end:
	ds	0C000h - rom_end, 0FFh
