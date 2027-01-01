; ============================================================================
;  game.asm — インタラクティブムービーの進行(場面の切り替え・入力の判定・矢印・効果音)
;
;  目次(バンク 1)の頭が MSXG のときだけ働く。表の形は docs/format.md 6 章、作るのは msxvideo/game.py。
;  映像と音の再生は main.asm / pcm.asm のまま。1 つの場面 = 1 本のクリップ(連続したバンク)。
;
;  ・game_tick は垂直帰線ごと(毎秒 59.92 回)に pcm_poll から呼ばれ、入力を読み、時刻を数え、判定する。
;    映像を描いている途中にも呼ばれるので、VRAM には書かない(書き込みの番地が壊れる)。
;    矢印は、場面に入るときに空いている VRAM へ指示ごとのスプライトの表を作っておき、
;    R#5・R#11 で見る表を切り替えて出し入れする。
;  ・判定の結果は g_ev と g_dest に置くだけで、映像の切り替えはコマの切れ目(main.asm)で行う。
;
;  スプライトの表は 1KB ごとの「枠」に置く(枠 s = VRAM s×400h。色 +000h、属性 +200h)
;    枠 7(1C00h) : 何も出さない   枠 16〜47(4000h〜): 指示 0〜31   枠 48(C000h): 残機
;
;  SC3 のずらし表示(cfg_mode = 4)では
;    ・相の入れ替え(shift_flip)も game_tick が垂直帰線の頭で行う。
;    ・相 B は R#23 で画面全体が 2 ドット上がり、スプライトも一緒に動く。矢印が揺れないよう、
;      y を 2 足した属性の表を +300h にも作っておき、相に合わせて R#5 で切り替える。
;    ・エンドロール(ND_ROLL が 0 でない場面)は、R#23 で 1 ドットずつ上へ送る(roll_tick)。
;      縦 256 ドット(ブロック 64 行)を輪にして使い、これから見える行はクリップのコマが書き足す(msxvideo/roll.py)。
;    ・SC3 はスプライトモード 1 なので、色は属性の 4 バイト目、終わりの印は y = 208。
; ============================================================================

g_active	equ	VARS + 60h	; 1: 1 = ゲームとして動いている
g_ev		equ	VARS + 61h	; 1: 1 = 次の場面へ移る(行き先は g_dest)
g_dest		equ	VARS + 62h	; 1
g_node		equ	VARS + 63h	; 1: いまの場面の番号
g_lives		equ	VARS + 64h	; 1
g_retry		equ	VARS + 65h	; 1: 再開地点の場面
g_tick		equ	VARS + 66h	; 2: 場面に入ってからの刻み
g_keys		equ	VARS + 68h	; 1: 前の刻みで押されていたもの
g_press		equ	VARS + 69h	; 1: いまの刻みで新しく押されたもの
g_cstate	equ	VARS + 6Ah	; 1: 0 = 次の指示を待っている、1 = 受付中
g_cleft		equ	VARS + 6Bh	; 1: 残りの指示の数
g_cptr		equ	VARS + 6Ch	; 2: いまの指示(g_cues の中)
g_close		equ	VARS + 6Eh	; 2: 受付の終わりの刻み
g_diff		equ	VARS + 70h	; 1: 難易度 0〜2
g_result	equ	VARS + 71h	; 1: 最後の判定 1 = 正解、2 = 違う入力、3 = 時間切れ
g_blank		equ	VARS + 72h	; 1: 1 = 画面を消している(最初のコマを描き終えたら出す)
g_sfx		equ	VARS + 73h	; 2: 効果音の次の位置(0 = 鳴っていない)
g_showp		equ	VARS + 75h	; 1: 矢印を出す難易度か
g_slot		equ	VARS + 76h	; 1: いまの指示の枠
g_over		equ	VARS + 77h	; 1: ゲームオーバーの場面
g_hearts	equ	VARS + 78h	; 1: 残機を出しておく残りの刻み
g_lives0	equ	VARS + 79h	; 1: 残機の初期値
g_tclip		equ	VARS + 7Ah	; 2: 表の番地(ページ 2)
g_tnode		equ	VARS + 7Ch	; 2
g_tcue		equ	VARS + 7Eh	; 2
g_nbuf		equ	VARS + 80h	; 16: いまの場面の表の写し
g_r5		equ	VARS + 90h	; 1: いま見せている枠の R#5(相 A のとき)
g_eos		equ	VARS + 91h	; 1: 属性の表の終わりの印(y)
g_rolln		equ	VARS + 92h	; 1: エンドロール: 次に 1 ドット送るまでの刻み
g_roll		equ	VARS + 93h	; 2: エンドロール: 送ったドット数
g_cues		equ	VARS + 100h	; 12 × 32: いまの場面の指示の写し

ND_CLIP	equ	g_nbuf + 0
ND_FLAGS equ	g_nbuf + 1		; bit0 ループ / bit1 飛ばせる / bit2 再開地点 / bit3 残機を戻す
ND_FIRST equ	g_nbuf + 2
ND_NCUE	equ	g_nbuf + 4
ND_END	equ	g_nbuf + 5
ND_START equ	g_nbuf + 6
ND_MISS	equ	g_nbuf + 7
ND_ROLL	equ	g_nbuf + 8		; エンドロール: 1 ドット送る間隔(刻み)。0 = ふつうの場面
ND_ROLLEND equ	g_nbuf + 9		; 2: 送るドット数

DEST_NONE equ	0FFh
DEST_RETRY equ	0FEh
SLOT_NONE equ	7
SLOT_CUE equ	16
SLOT_LIFE equ	48
K_BTN	equ	10h
COL_FACE equ	15			; 矢印の色(パレット 15 番。game.py がどのクリップでも同じ色にする)
HEART_T	equ	120
BLINK_T	equ	20			; 残りがこの刻みを切ったら点滅

; ============================================================================
;  起動(main.asm の start から。バンク 1 がページ 2 に見えている)
; ============================================================================
game_start:
	ld	a, (8005h)
	ld	(cfg_mode), a
	ld	hl, pal_buf		; パレットは場面ごとに書く。まず全部黒
	ld	de, pal_buf + 1
	ld	bc, 31
	ld	(hl), 0
	ldir
	call	screen_init
	call	ram_page0
	ld	hl, VARS
	ld	de, VARS + 1
	ld	bc, 17h
	ld	(hl), 0
	ldir				; 統計(cfg_ より前)
	ld	hl, g_active
	ld	de, g_active + 1
	ld	bc, 200h - 61h
	ld	(hl), 0
	ldir
	ld	hl, 0
	ld	(st_frames), hl
	ld	(st_dmax), hl
	ld	(st_flips), hl

	call	set_index_bank		; A = 1
	ld	(g_active), a
	ld	(g_blank), a
	ld	a, (8006h)
	ld	(g_dest), a
	ld	a, (8009h)
	ld	(g_lives0), a
	ld	(g_lives), a
	ld	a, (800Ah)
	ld	(g_over), a
	ld	a, (800Bh)
	ld	(g_diff), a
	ld	e, a
	ld	d, 0
	ld	hl, 8016h
	add	hl, de
	ld	a, (hl)
	ld	(g_showp), a
	ld	de, 8000h
	ld	hl, (800Ch)
	add	hl, de
	ld	(g_tclip), hl
	ld	hl, (800Eh)
	add	hl, de
	ld	(g_tnode), hl
	ld	hl, (8010h)
	add	hl, de
	ld	(g_tcue), hl

	ld	b, 07h			; スプライトモード 2(SC4): R#5 の下位 3 ビットは 1、終わりの印は 216
	ld	c, 0D8h
	ld	a, (cfg_mode)
	cp	4
	jr	nz, gs_sprmode
	ld	b, 04h			; モード 1(SC3): 枠 + 200h、終わりの印は 208
	ld	c, 0D0h
gs_sprmode:
	ld	a, b
	ld	(ss_low + 1), a
	ld	a, c
	ld	(g_eos), a

	call	g_off			; 画面を消す(スプライトは 16×16 の 2 倍)
	ld	a, (RG8SAV)
	or	20h			; TP = 1
	and	0FDh			; SPD = 0(スプライトを出す)
	ld	e, 8
	call	wrreg

	; ---- 矢印などの絵を 3800h へ ----
	ld	hl, 3800h
	call	vaddr_w
	ld	hl, (8012h)
	ld	de, 8000h
	add	hl, de
	ld	a, (8014h)		; 絵の数(1 つ 32 バイト)
	ld	b, a
	ld	c, 98h
gs_pat:
	push	bc
	ld	b, 32
	otir
	pop	bc
	djnz	gs_pat
	; ---- 何も出さない表 ----
	ld	d, 2
gs_none:
	ld	a, SLOT_NONE
	call	slot_addr
	ld	a, (g_eos)
	out	(98h), a
	inc	d
	bit	2, d
	jr	z, gs_none

	; ---- PSG: A だけ音を出す。ジョイスティックは 1 番の口 ----
	ld	hl, psg_init
	ld	b, 4
gs_psg:
	ld	a, (hl)
	out	(0A0h), a
	inc	hl
	ld	a, (hl)
	out	(0A1h), a
	inc	hl
	djnz	gs_psg
	ld	a, 15
	out	(0A0h), a
	in	a, (0A2h)
	and	0BFh
	or	03h
	out	(0A1h), a

	; ---- PCM の見回りから game_tick を呼ぶ(pcm.asm の pp_game) ----
	ld	a, 18h			; jr(ずらし表示では nop になっている)
	ld	(pp_hook), a
	ld	a, pp_game - (pp_hook + 2)
	ld	(pp_hook + 1), a
	ld	hl, 0A55Ah
	ld	(st_magic), hl

; ============================================================================
;  場面に入る。行き先は g_dest(FEh = 残機を減らして再開地点へ、FFh = 止まる)
; ============================================================================
g_enter:
	call	pp_mute			; 前の場面の音を止める
	ld	a, (g_dest)
	cp	DEST_NONE
	jp	z, g_stop
	cp	DEST_RETRY
	jr	nz, ge_node
	ld	hl, g_lives
	dec	(hl)
	ld	a, (g_retry)
	jr	nz, ge_node
	ld	a, (g_over)
ge_node:
	ld	(g_node), a
	call	g_off
	ld	a, SLOT_NONE
	call	slot_show
	ld	a, (ND_ROLL)		; 前の場面がエンドロールなら、画面の下の行(動画が使わない所)を黒に戻す
	or	a
	jr	z, ge_noroll
	ld	hl, 0600h
	call	roll_clear
	ld	hl, 1600h
	call	roll_clear
ge_noroll:
	xor	a
	ld	(sh_roll + 1), a
	call	set_index_bank		; A = 1
	ld	(g_blank), a

	ld	a, (g_node)		; 場面の表を写す
	ld	l, a
	ld	h, 0
	add	hl, hl
	add	hl, hl
	add	hl, hl
	add	hl, hl
	ld	de, (g_tnode)
	add	hl, de
	ld	de, g_nbuf
	ld	bc, 16
	ldir
	ld	a, (ND_FLAGS)
	bit	2, a
	jr	z, ge_noretry
	ld	a, (g_node)
	ld	(g_retry), a
ge_noretry:
	ld	a, (ND_FLAGS)
	bit	3, a
	jr	z, ge_nolives
	ld	a, (g_lives0)
	ld	(g_lives), a
ge_nolives:
	ld	a, (ND_FLAGS)
	and	01h
	ld	(cfg_loop), a

	ld	a, (ND_CLIP)		; クリップの表(48 バイトずつ)
	ld	l, a
	ld	h, 0
	add	hl, hl
	add	hl, hl
	add	hl, hl
	add	hl, hl
	ld	d, h
	ld	e, l
	add	hl, hl
	add	hl, de
	ld	de, (g_tclip)
	add	hl, de
	ld	e, (hl)
	inc	hl
	ld	d, (hl)
	inc	hl
	ld	(cfg_base), de
	ld	e, (hl)
	inc	hl
	ld	d, (hl)
	inc	hl
	ld	(cfg_nchunks), de
	inc	hl
	inc	hl
	inc	hl
	inc	hl
	ld	e, (hl)
	inc	hl
	ld	d, (hl)
	ld	(cfg_period), de
	inc	hl
	inc	hl
	ld	a, (hl)			; 圧縮の種類
	call	pack_setup
	ld	de, 5
	add	hl, de
	xor	a			; パレット(画面は消えている)
	ld	e, 16
	call	wrreg
	ld	bc, 32 * 256 + 9Ah
	otir

	ld	a, (ND_NCUE)
	ld	(g_cleft), a
	or	a
	jr	z, ge_nocue
	ld	l, a			; 指示を写す(12 バイトずつ)
	ld	h, 0
	call	mul12
	ld	b, h
	ld	c, l
	ld	hl, (ND_FIRST)
	call	mul12
	ld	de, (g_tcue)
	add	hl, de
	ld	de, g_cues
	ldir
	call	build_cues
	call	build_hearts
	ld	a, HEART_T
ge_nocue:
	ld	(g_hearts), a
	ld	hl, g_cues
	ld	(g_cptr), hl
	ld	hl, 0
	ld	(g_tick), hl
	ld	(g_roll), hl
	ld	a, (ND_ROLL)
	ld	(g_rolln), a
	xor	a
	ld	(g_cstate), a
	ld	(g_ev), a
	ld	a, SLOT_CUE
	ld	(g_slot), a
	jp	play

g_stop:
	ld	hl, 5AA5h
	ld	(st_magic), hl
	jr	$

mul12:					; HL = HL × 12
	add	hl, hl
	add	hl, hl
	ld	d, h
	ld	e, l
	add	hl, hl
	add	hl, de
	ret

; ---- 映像が最後まで来た: 音の残りを鳴らし切ってから次へ ----
g_clipend:
	call	pcm_poll
	ld	a, (g_ev)
	or	a
	jp	nz, g_enter
	ld	a, (a_ended)
	or	a
	jr	z, g_clipend
	ld	a, (ND_END)
	ld	(g_dest), a
	jp	g_enter

; ---- 画面を消す / 出す ----
g_off:
	ld	a, (RG1SAV)
	and	0BFh
	or	03h
	ld	e, 1
	jp	wrreg
g_on:
	ld	a, (RG1SAV)
	or	43h
	ld	e, 1
	call	wrreg
	xor	a
	ld	(g_blank), a
	ret

; ============================================================================
;  スプライトの表
; ============================================================================
; VRAM の書き込みの番地を、枠 A の D(0 = 色、2 = 属性)× 100h にする
slot_addr:
	push	af
	rrca
	rrca
	rrca
	rrca
	and	0Fh
	ld	e, 14
	call	wrreg
	xor	a
	out	(99h), a
	pop	af
	and	0Fh
	add	a, a
	add	a, a
	or	d
	or	40h
	out	(99h), a
	ret

; 枠 A の表を見せる(VRAM には触らない。A だけ壊す)
slot_show:
	push	af
	add	a, a
	add	a, a
	add	a, a
ss_low:
	or	07h			; ★書き換える: スプライトモード 1 では 04h
	ld	(g_r5), a
	push	hl
	ld	hl, sh_phase + 1	; 相 B なら +300h の表(SC4 ではいつも 0)
	or	(hl)
	pop	hl
	out	(99h), a
	ld	a, 80h + 5
	out	(99h), a
	pop	af
	rlca
	rlca
	rlca
	and	07h
	out	(99h), a
	ld	a, 80h + 11
	out	(99h), a
	ret

; 指示ごとに、面(パレット 15)と縁(黒)の 2 枚
build_cues:
	ld	a, (ND_NCUE)
	ld	b, a
	ld	hl, g_cues + 6
	ld	c, SLOT_CUE
bc_loop:
	push	bc
	ld	a, c
	ld	d, 0
	call	slot_addr
	ld	a, COL_FACE
	call	out16
	xor	a
	call	out16
	pop	bc
	push	bc
	ld	d, 2
	call	bc_table
	ld	d, 3			; 相 B の表
	call	bc_table
	pop	bc
	ld	de, 12
	add	hl, de
	inc	c
	djnz	bc_loop
	ret
; 枠 C の属性の表(D = 2: 相 A、3: 相 B)。HL = 指示の絵の番号の所。BC・HL は壊さない
bc_table:
	push	bc
	ld	a, c
	call	slot_addr
	push	de
	ld	a, (hl)			; 絵 1〜(0 = 出さない)
	or	a
	jr	z, bc_end
	dec	a
	add	a, a
	add	a, a
	add	a, a			; 面と縁で 2 つずつ × 4
	ld	c, a
	inc	hl
	ld	b, (hl)			; x
	inc	hl
	ld	e, (hl)			; y
	dec	hl
	dec	hl
	bit	0, d
	ld	d, b
	jr	z, bc_y
	inc	e
	inc	e
bc_y:
	call	bc_attr
	ld	a, c
	add	a, 4
	ld	c, a
	call	bc_attr
bc_end:
	ld	a, (g_eos)
	out	(98h), a
	pop	de
	pop	bc
	ret
bc_attr:				; y・x・絵・色(色はモード 1 だけが見る。絵は偶数番が面、奇数番が縁)
	ld	a, e
	out	(98h), a
	ld	a, d
	out	(98h), a
	ld	a, c
	out	(98h), a
	and	04h
	ld	a, COL_FACE
	jr	z, ba_col
	xor	a
ba_col:
	out	(98h), a
	ret
out16:
	ld	b, 16
o16:
	out	(98h), a
	djnz	o16
	ret

; 残機の数だけハートを左上に並べる(最大 5)
build_hearts:
	ld	a, SLOT_LIFE
	ld	d, 0
	call	slot_addr
	ld	c, 5
	ld	a, COL_FACE
bh_col:
	call	out16
	dec	c
	jr	nz, bh_col
	ld	d, 2
	ld	e, 11
	call	bh_table
	ld	d, 3			; 相 B の表
	ld	e, 13
bh_table:				; D = 枠の中の位置、E = y
	push	de
	ld	a, SLOT_LIFE
	call	slot_addr
	pop	de
	ld	a, (g_lives)
	cp	6
	jr	c, bh_n
	ld	a, 5
bh_n:
	or	a
	jr	z, bh_end
	ld	b, a
	ld	d, 12
	ld	c, 40			; 絵 10 番 × 4
bh_loop:
	call	bc_attr
	ld	a, d
	add	a, 20
	ld	d, a
	djnz	bh_loop
bh_end:
	ld	a, (g_eos)
	out	(98h), a
	ret

; ============================================================================
;  毎秒 59.92 回の処理(pcm_poll から裏のレジスタのまま呼ばれる。A だけ壊す)
; ============================================================================
game_tick:
	in	a, (99h)		; S#2
	and	40h			; VR
gt_vr:
	cp	0			; ★書き換える: 前に見た VR
	ret	z
	ld	(gt_vr + 1), a
	or	a
	ret	z			; 帰線の終わり
	push	hl
	push	de
	push	bc
	ld	a, (cfg_mode)
	cp	4
	jr	nz, gt_noflip
	call	shift_flip		; ずらし表示: 相を入れ替え、矢印の表も合わせる
	ld	a, (g_r5)
	ld	hl, sh_phase + 1
	or	(hl)
	out	(99h), a
	ld	a, 80h + 5
	out	(99h), a
gt_noflip:
	ld	hl, (g_tick)
	inc	hl
	ld	(g_tick), hl
	call	roll_tick
	call	read_keys
	call	sfx_tick
	ld	a, (g_ev)
	or	a
	call	z, gt_logic
	pop	bc
	pop	de
	pop	hl
	ret

; ---- エンドロール: 決まった間隔で 1 ドット送る。終わりまで来たら止まったまま ----
roll_tick:
	ld	a, (ND_ROLL)
	or	a
	ret	z
	ld	hl, g_rolln
	dec	(hl)
	ret	nz
	ld	(hl), a
	ld	hl, (g_roll)
	ld	de, (ND_ROLLEND)
	or	a
	sbc	hl, de
	ret	nc
	add	hl, de
	inc	hl
	ld	(g_roll), hl
	ld	a, l
	ld	(sh_roll + 1), a	; 次の相の入れ替えから効く
	ret

; VRAM の HL から 512 バイトを 0 にする
roll_clear:
	call	vaddr_w
	ld	bc, 2
	xor	a
rc_loop:
	out	(98h), a
	djnz	rc_loop
	dec	c
	jr	nz, rc_loop
	ret

; ---- 入力: bit0 上 / 1 下 / 2 左 / 3 右 / 4 ボタン ----
read_keys:
	in	a, (0AAh)
	and	0F0h
	or	8			; 8 行目: → ↓ ↑ ← DEL INS HOME SPACE
	out	(0AAh), a
	in	a, (0A9h)
	cpl
	ld	b, a
	ld	a, 14
	out	(0A0h), a
	in	a, (0A2h)		; ジョイスティック: 上 下 左 右 A B(押すと 0)
	cpl
	ld	c, a
	and	0Fh
	bit	5, b
	jr	z, rk1
	or	01h
rk1:
	bit	6, b
	jr	z, rk2
	or	02h
rk2:
	bit	4, b
	jr	z, rk3
	or	04h
rk3:
	bit	7, b
	jr	z, rk4
	or	08h
rk4:
	bit	0, b
	jr	z, rk5
	or	K_BTN
rk5:
	ld	b, a
	ld	a, c
	and	30h
	ld	a, b
	jr	z, rk6
	or	K_BTN
rk6:
	ld	b, a
	ld	a, (g_keys)
	cpl
	and	b
	ld	(g_press), a		; 新しく押されたものだけ
	ld	a, b
	ld	(g_keys), a
	ret

gt_logic:
	; ---- スペースで始める / 飛ばす ----
	ld	a, (g_press)
	and	K_BTN
	jr	z, gl_hearts
	ld	a, (ND_START)
	cp	DEST_NONE
	jr	nz, gl_go_ok
	ld	a, (ND_FLAGS)
	bit	1, a
	jr	z, gl_hearts
	ld	a, (ND_END)
	jr	gl_go
gl_go_ok:
	ld	hl, sfx_ok
	ld	(g_sfx), hl
gl_go:					; A = 行き先
	ld	(g_dest), a
	ld	a, 1
	ld	(g_ev), a
	ret

gl_hearts:
	ld	a, (g_hearts)
	or	a
	jr	z, gl_cue
	dec	a
	ld	(g_hearts), a
	ld	b, SLOT_NONE
	jr	z, gl_hset
	ld	b, SLOT_LIFE
gl_hset:
	ld	a, (g_cstate)
	or	a
	ld	a, b
	call	z, slot_show		; 矢印が出ていればそちらを優先

gl_cue:
	ld	a, (g_cleft)
	or	a
	ret	z
	ld	a, (g_cstate)
	or	a
	jr	nz, gl_open

	; ---- 次の指示の時刻を待つ(それまでの押しは無視)----
	ld	hl, (g_cptr)
	ld	e, (hl)
	inc	hl
	ld	d, (hl)
	inc	hl
	push	hl
	ld	hl, (g_tick)
	or	a
	sbc	hl, de
	pop	hl
	ret	c
	ld	a, (g_diff)		; 受付の終わり = 出す時刻 + 難易度の長さ
	ld	c, a
	ld	b, 0
	add	hl, bc
	ld	l, (hl)
	ld	h, 0
	add	hl, de
	ld	(g_close), hl
	ld	a, 1
	ld	(g_cstate), a
	jr	gl_show

	; ---- 受付中 ----
gl_open:
	ld	a, (g_press)
	or	a
	jr	z, gl_time
	ld	hl, (g_cptr)
	ld	bc, 5
	add	hl, bc
	ld	b, a
	ld	a, (hl)			; 正解の入力
	cpl
	and	b
	jr	nz, gl_wrong
	ld	bc, 4
	add	hl, bc
	ld	c, (hl)			; 正解のときの行き先
	ld	hl, sfx_ok
	ld	(g_sfx), hl
	ld	a, 1
	ld	(g_result), a
	ld	a, SLOT_NONE
	call	slot_show
	xor	a
	ld	(g_cstate), a
	ld	hl, g_cleft
	dec	(hl)
	ld	hl, g_slot
	inc	(hl)
	ld	hl, (g_cptr)
	ld	de, 12
	add	hl, de
	ld	(g_cptr), hl
	ld	a, c
	cp	DEST_NONE
	ret	z			; 映像はそのまま続く
	jp	gl_go

gl_time:
	ld	hl, (g_close)
	ld	de, (g_tick)
	or	a
	sbc	hl, de
	jr	c, gl_late
	jr	z, gl_late
	ld	a, h
	or	a
	ret	nz
	ld	a, l
	cp	BLINK_T
	ret	nc
	bit	2, a
	jr	nz, gl_show
	ld	a, SLOT_NONE
	jp	slot_show
gl_show:
	ld	a, (g_showp)
	or	a
	ret	z
	ld	a, (g_slot)
	jp	slot_show

gl_wrong:
	ld	a, 2
	jr	gl_fail
gl_late:
	ld	a, 3
gl_fail:
	ld	(g_result), a
	ld	hl, sfx_ng
	ld	(g_sfx), hl
	ld	a, SLOT_NONE
	call	slot_show
	ld	hl, (g_cptr)
	ld	de, 10
	add	hl, de
	ld	a, (hl)
	cp	DEST_NONE
	jp	nz, gl_go
	ld	a, (ND_MISS)
	jp	gl_go

; ============================================================================
;  効果音(PSG の A)。1 刻みごとに 周期の下位・上位・音量。上位 FFh = 終わり
; ============================================================================
sfx_tick:
	ld	hl, (g_sfx)
	ld	a, h
	or	a
	ret	z
	inc	hl
	ld	a, (hl)
	dec	hl
	inc	a
	jr	z, sfx_end
	xor	a
	call	sfx_reg
	ld	a, 1
	call	sfx_reg
	ld	a, 8
	call	sfx_reg
	ld	(g_sfx), hl
	ret
sfx_reg:
	out	(0A0h), a
	ld	a, (hl)
	out	(0A1h), a
	inc	hl
	ret
sfx_end:
	ld	h, a
	ld	l, a
	ld	(g_sfx), hl
	ld	a, 8
	out	(0A0h), a
	xor	a
	out	(0A1h), a
	ret

psg_init:
	db	7, 0BEh, 8, 0, 9, 0, 10, 0
sfx_ok:
	db	0D6h, 0, 13, 0D6h, 0, 13, 0D6h, 0, 12, 0AAh, 0, 13, 0AAh, 0, 13
	db	8Fh, 0, 13, 8Fh, 0, 12, 8Fh, 0, 11, 8Fh, 0, 9, 8Fh, 0, 7, 8Fh, 0, 4
	db	0, 0FFh
sfx_ng:
	db	0, 3, 14, 0, 3, 14, 40h, 3, 14, 80h, 3, 14, 0C0h, 3, 13, 0, 4, 13
	db	40h, 4, 13, 80h, 4, 12, 0C0h, 4, 12, 0, 5, 11, 40h, 5, 11, 80h, 5, 10
	db	0C0h, 5, 9, 0, 6, 8, 40h, 6, 6, 80h, 6, 4
	db	0, 0FFh
