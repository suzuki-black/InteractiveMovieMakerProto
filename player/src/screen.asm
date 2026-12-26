; ============================================================================
;  screen.asm — 画面の初期化(モード、パレット、VRAM の消去、ネームテーブル)
;  VRAM の番地は msxvideo/modes.py と合わせること
;    SC3 : パターンジェネレータ 0000h、ネームテーブル 0800h
;    SC3 のずらし表示 : 相 A 0000h、相 B 1000h、ネームテーブル 0800h(32 行)
;    SC4 : パターンジェネレータ 0000h、ネームテーブル 1800h、カラーテーブル 2000h
;    SC5 : 0000h〜(1 行 128 バイト)  SC12: 0000h〜(1 行 256 バイト。SCREEN 8 に R#25 の YJK を立てる)
; ============================================================================

RG1SAV	equ	0F3E0h
RG9SAV	equ	0FFE8h

screen_init:
	ld	a, (cfg_mode)
	ld	e, a
	ld	d, 0
	ld	hl, mode_tab
	add	hl, de
	ld	a, (hl)
	call	CHGMOD
	di
	; 画面を消している間に整える
	ld	a, (RG1SAV)
	and	0BFh
	ld	e, 1
	call	wrreg
	xor	a
	ld	e, 7			; 周りの色 = 0(黒)
	call	wrreg
	ld	a, (RG8SAV)
	or	22h			; TP = 1(0 番も不透明な色)、SPD = 1(スプライトを止める。VDP の手が空く)
	ld	e, 8
	call	wrreg
	ld	a, (cfg_mode)
	sub	2
	cp	2			; CY = SC5・SC12
	ld	a, (RG9SAV)
	jr	nc, si_192
	or	80h			; SC5・SC12 は 212 行
	jr	si_9
si_192:
	and	7Fh
si_9:
	ld	e, 9
	call	wrreg
	ld	a, (cfg_mode)
	cp	3
	ld	a, 08h			; YJK = 1、YAE = 0(SCREEN 12)
	jr	z, si_25
	ld	a, (cfg_mode)
	cp	4
	ld	a, 02h			; ずらし表示: MSK = 1(横にずらすと出る左の余白を隠す)
	jr	z, si_25
	xor	a
si_25:
	ld	e, 25
	call	wrreg

	; ---- VRAM 0000h〜FFFFh を 0 にする(16KB ずつ R#14 を変える)----
	ld	d, 0
si_clr_bank:
	ld	a, d
	ld	e, 14
	call	wrreg
	xor	a
	out	(99h), a
	ld	a, 40h
	out	(99h), a
	ld	bc, 0			; 16KB = 64 × 256
	ld	b, 64
	xor	a
si_clr:
	out	(98h), a
	dec	c
	jr	nz, si_clr
	djnz	si_clr
	inc	d
	ld	a, d
	cp	4
	jr	nz, si_clr_bank

	; ---- ネームテーブル ----
	ld	a, (cfg_mode)
	or	a
	jr	z, si_name3
	cp	4
	jr	z, si_name3
	dec	a
	jr	z, si_name4
	jr	si_pal
si_name3:				; SC3: 0800h。行 r の名前 = (r / 4) × 32 + 列
	ld	hl, 0800h
	call	vaddr_w
	ld	d, 0			; 行
si_n3_row:
	ld	a, d
	and	0FCh
	add	a, a
	add	a, a
	add	a, a			; (r / 4) × 32
	ld	b, 32
si_n3_col:
	out	(98h), a
	inc	a
	djnz	si_n3_col
	inc	d
	ld	a, d
	cp	32			; 24 行より下は、ずらし表示で下の端に 2 ドットだけ出る
	jr	nz, si_n3_row
	jr	si_pal
si_name4:				; SC4: 1800h。0〜255 を 3 回
	ld	hl, 1800h
	call	vaddr_w
	ld	d, 3
si_n4:
	xor	a
si_n4b:
	out	(98h), a
	inc	a
	jr	nz, si_n4b
	dec	d
	jr	nz, si_n4

si_pal:
	; ---- パレット(SC12 では使われないが書いておく)----
	xor	a
	ld	e, 16
	call	wrreg
	ld	hl, pal_buf
	ld	b, 32
	ld	c, 9Ah
	otir
	; ---- FILL のバイト → ドット ----
	ld	a, (cfg_mode)
	cp	2
	ld	a, 1
	jr	z, si_shift
	xor	a
si_shift:
	ld	(cfg_shift), a
	; ---- 画面を出す ----
	ld	a, (RG1SAV)
	or	40h
	ld	e, 1
	call	wrreg
	; ---- R#15 = 2 のままにする(99h を読むと S#2。FILL の終わり(CE)を 1 回の読みで見られる)----
	;      再生中は割込みを止めていて、ほかに S#0 を読む人はいない
	ld	a, 2
	ld	e, 15
	call	wrreg
	ld	a, (cfg_mode)
	cp	4
	ret	nz
	ld	hl, 0			; nop 2 つ: PCM の見回りのたびに shift_tick を呼ぶ
	ld	(pp_hook), hl
	ret

; ---- ずらし表示: 垂直帰線に入ったら相を入れ替える(pcm_poll から、裏のレジスタのまま呼ぶ。A だけ壊す)----
;   相 A: R#4 = 0(0000h)、R#23 = 0、R#27 = 0
;   相 B: R#4 = 2(1000h)、R#23 = 2(上へ 2 ドット)、R#27 = 2(右へ 2 ドット)… 値はどれも 0 か 2
;   見回りは VRAM の番地の 2 バイトの途中では呼ばれないので、99h に書いてもよい
shift_tick:
	in	a, (99h)		; S#2
	and	40h			; VR
sh_vr:
	cp	0			; ★書き換える: 前に見た VR
	ret	z
	ld	(sh_vr + 1), a
	or	a
	ret	z			; 帰線の終わり
shift_flip:				; ゲームでは game_tick からここを呼ぶ
sh_phase:
	ld	a, 0			; ★書き換える: いまの相(0 / 2)
	xor	2
	ld	(sh_phase + 1), a
	out	(99h), a
	ld	a, 80h + 4
	out	(99h), a
	ld	a, (sh_phase + 1)
sh_roll:
	add	a, 0			; ★書き換える: エンドロールで送ったドット数(ふだんは 0)
	out	(99h), a
	ld	a, 80h + 23
	out	(99h), a
	ld	a, (sh_phase + 1)
	out	(99h), a
	ld	a, 80h + 27
	out	(99h), a
	push	hl
	ld	hl, (st_flips)
	inc	hl
	ld	(st_flips), hl
	pop	hl
	ret

; A を R#E へ
wrreg:
	out	(99h), a
	ld	a, e
	or	80h
	out	(99h), a
	ret

; VRAM の書き込みの番地を HL(0000h〜3FFFh、R#14 = 0)にする
vaddr_w:
	xor	a
	ld	e, 14
	call	wrreg
	ld	a, l
	out	(99h), a
	ld	a, h
	and	3Fh
	or	40h
	out	(99h), a
	ret

mode_tab:
	db	3, 4, 5, 8, 3
