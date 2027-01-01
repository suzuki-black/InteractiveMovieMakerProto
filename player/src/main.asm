; ============================================================================
;  main.asm — MSX turbo R 用 動画再生ツール(本体)。RAM の C000h〜 で動く
;
;  boot.asm が ROM(バンク 0、4000h〜)からここへ写して飛んでくる。
;  ROM の並び(msxvideo pack が作る)
;    バンク 0 : 再生ツール   バンク 1 : 目次(index.bin)   バンク 2〜 : チャンク(1 チャンク = 1 バンク)
;  窓(ASCII16)
;    ページ 1(4000h〜7FFFh、レジスタ 6000h): 音声の読み手が使う
;    ページ 2(8000h〜BFFFh、レジスタ 7000h): 映像の読み手が使う(起動時は目次を読む)
;    ASCII16X(openMSX 22.0 で確かめた)は、バンク番号の 8 ビット目を書き込み番地の A8 で渡す。
;    6000h + (bit8 × 100h) に下位 8 ビットを書けば、ASCII16 でも ASCII16X でも同じ書き方で済む。
;    ASCII8(cfg_map = 1)は 8KB ずつなので、6000h・6800h / 7000h・7800h に 2n・2n+1 を書く。
;    ASCII16X では 6800h も 6000h と同じレジスタなので、両方に書いて済ませることはできない。
;
;  再生は R800(DRAM モード)・割込み禁止で行う。VDP への 1 バイトは R800 だと 8.67µs で Z80 の OUTI(5.45µs)
;  より遅いが、命令の読み取りと PCM の見回り(8kHz で 1 秒 8000 回)が Z80 では時間の 3〜4 割を食い、
;  openMSX で測ると R800 のほうが速かった(SC5 の元動画で、飛ばしたコマ 12 → 0。docs/性能.md)。
;  長い同じ値の並びは VDP の HMMV(FILL)に塗らせて、CPU の書き込みを減らす。
;
;  高圧縮のクリップ(unpack.asm)では、命令列を先に RAM へ戻してから描く。
;
;  命令の表は msxvideo/codec.py と docs/format.md と同じ。
; ============================================================================

RSLREG	equ	0138h
ENASLT	equ	0024h
CHGMOD	equ	005Fh
CHGCPU	equ	0180h
EXPTBL	equ	0FCC1h
RG8SAV	equ	0FFE7h

F_CONT	equ	04h			; 記録のフラグ(bit0 KEY・bit1 MORE は bit 命令で直接見る)
	if	defined CPUMODE
	else
CPUMODE	equ	82h
	endif
SKIP_LAG equ	2			; 映像がこのコマ数以上遅れたら、追いつけるキーフレームまで飛ばす

; ---- RAM の変数(番地を固定して、openMSX の試験から読めるようにする)----
VARS	equ	0E000h
st_magic	equ	VARS + 00h	; 2: A55Ah = 初期化が済んで再生中、5AA5h = 最後まで再生して止まった
v_frame		equ	VARS + 02h	; 2: 映像のコマの番号(描いている/描き終えたコマ)
a_frame		equ	VARS + 04h	; 2: 音声のコマの番号(いま鳴っているコマ)
st_skips	equ	VARS + 06h	; 2: コマ飛ばしで飛ばしたコマの数
st_waits	equ	VARS + 08h	; 2: 描く前に待ったコマの数(間に合っていたコマ)
st_late		equ	VARS + 0Ah	; 2: 待たずに描いたコマの数(遅れていたコマ)
v_chunk		equ	VARS + 0Ch	; 2: 映像の読み手のチャンク
a_chunk		equ	VARS + 0Eh	; 2: 音声の読み手のチャンク
v_ptr		equ	VARS + 10h	; 2
a_next		equ	VARS + 12h	; 2: 音声の読み手の次の記録の番地(ページ 1 の窓)
a_flags		equ	VARS + 15h	; 1
a_ended		equ	VARS + 16h	; 1
st_loops	equ	VARS + 17h	; 1: ループした回数
cfg_mode	equ	VARS + 18h	; 1: 0=SC3 1=SC4 2=SC5 3=SC12 4=SC3 のずらし表示
cfg_loop	equ	VARS + 19h	; 1
cfg_nchunks	equ	VARS + 1Ah	; 2
cfg_period	equ	VARS + 1Ch	; 2: 1 サンプルの間隔(システムタイマのカウント × 256)
cfg_slot	equ	VARS + 1Eh	; 1
w_chunk		equ	VARS + 20h	; 2: コマ飛ばしの下見
w_frame		equ	VARS + 22h	; 2
c_ok		equ	VARS + 24h	; 1
c_chunk		equ	VARS + 26h	; 2
c_frame		equ	VARS + 28h	; 2
c_ptr		equ	VARS + 2Ah	; 2
st_frames	equ	VARS + 2Ch	; 2: 描いたコマの数(飛ばしたコマを除く)
st_dmax		equ	VARS + 2Eh	; 2: 1 コマを描くのにかかった最大の時間(システムタイマのカウント。下位 16 ビット)
st_phase	equ	VARS + 30h	; 1: 1 = 前のコマを描き終えて、次のコマの時刻を待っている(VRAM = 前のコマ)
cfg_frames	equ	VARS + 32h	; 2: 総フレーム数(下位 16 ビット)
st_drawn	equ	VARS + 34h	; 2: 描き終えたコマの番号(試験が VRAM を読む目印)
v_flags		equ	VARS + 36h	; 1: 今の記録のフラグ
cfg_shift	equ	VARS + 37h	; 1: FILL のバイト → ドット(1 = ×2: SC5、0: SC12)
st_flips	equ	VARS + 38h	; 2: ずらし表示で相を入れ替えた回数
cfg_base	equ	VARS + 3Ah	; 2: チャンク 0 のバンク(ゲームではクリップごとに変わる)
cfg_map		equ	VARS + 3Ch	; 1: 1 = ASCII8(8KB のバンクを 2 つずつ切り替える)。boot.asm が書く
pal_buf		equ	VARS + 40h	; 32: パレット

	org	0C000h

start:
	di
	; ---- ページ 2 をこのカートリッジのスロットにする(ページ 1 と同じスロット)----
	call	RSLREG
	rrca
	rrca
	and	03h
	ld	c, a
	ld	b, 0
	ld	hl, EXPTBL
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
	ld	(cfg_slot), a
	ld	h, 80h
	call	ENASLT
	di
	; ---- CPU を選ぶ(CPUMODE: 80h = Z80、82h = R800 の DRAM モード)----
	ld	a, CPUMODE
	call	CHGCPU
	di
	; ---- 目次を読む(バンク 1 をページ 2 へ)----
	call	set_index_bank
	ld	hl, (8000h)
	ld	de, 'M' + 'S' * 256
	or	a
	sbc	hl, de
	jp	nz, bad_index
	ld	hl, 2
	ld	(cfg_base), hl
	xor	a
	ld	(g_active), a
	ld	(g_ev), a
	ld	(g_blank), a
	ld	a, (8003h)
	cp	'G'			; MSXG: インタラクティブムービー(game.asm)
	jp	z, game_start
	ld	a, (8005h)
	ld	(cfg_mode), a
	ld	hl, (800Ch)		; 総フレーム数(下位 16 ビット)
	ld	(cfg_frames), hl
	ld	hl, (8014h)		; チャンク数
	ld	(cfg_nchunks), hl
	; 追補の位置 = 8000h + 22 + 13 × チャンク数
	ld	d, h
	ld	e, l
	add	hl, hl			; ×2
	add	hl, de			; ×3
	add	hl, hl			; ×6
	add	hl, hl			; ×12
	add	hl, de			; ×13
	ld	de, 8000h + 22
	add	hl, de
	ld	a, (hl)
	cp	'P'
	jp	nz, bad_index
	inc	hl
	inc	hl
	inc	hl
	inc	hl
	ld	de, pal_buf
	ld	bc, 32
	ldir
	ld	e, (hl)
	inc	hl
	ld	d, (hl)
	inc	hl
	ld	(cfg_period), de
	ld	a, (hl)
	ld	b, a
	and	01h
	ld	(cfg_loop), a
	ld	a, b
	rrca
	call	pack_setup		; bit1-2 映像の圧縮、bit3 音声 2 ビット

	call	screen_init
	call	ram_page0

	ld	hl, 0
	ld	(st_skips), hl
	ld	(st_waits), hl
	ld	(st_late), hl
	ld	(st_frames), hl
	ld	(st_dmax), hl
	ld	(st_flips), hl
	xor	a
	ld	(st_loops), a
	ld	hl, 0A55Ah
	ld	(st_magic), hl

; ============================================================================
;  再生
; ============================================================================
play:
	ld	de, 0
	ld	(v_chunk), de
	call	set_vbank
	ld	hl, 0FFFFh
	ld	(v_frame), hl
	ld	(st_drawn), hl
	ld	(a_frame), hl		; 音はまだ始まっていない
	ld	a, (v_pack)
	or	a
	jp	nz, p_play		; 高圧縮のクリップ(unpack.asm)
	call	pcm_start
	ld	hl, 8000h
v_record:
	ld	a, (g_ev)		; 場面が変わる(ゲームのときだけ)
	or	a
	jp	nz, g_enter
	ld	a, (hl)
	cp	0FFh
	jr	nz, v_rec_ok
	call	video_next_chunk	; CY = 最後まで来た(止める設定)
	jp	c, play_end
	jr	v_record
v_rec_ok:
	ld	(v_flags), a
	bit	2, a			; F_CONT: 前の記録の続き(同じコマ)
	jr	nz, v_decode
	ld	de, (v_frame)
	inc	de
	ld	(v_frame), de
	ld	(v_ptr), hl
	call	frame_sync		; 音声がこのコマに来るまで待つ(遅れていればコマを飛ばす)
	ld	a, (g_ev)
	or	a
	jp	nz, g_enter
	ld	hl, (st_frames)
	inc	hl
	ld	(st_frames), hl
	ld	hl, (v_ptr)
	ld	a, (hl)			; 飛ばしたときは別の記録になっている
	ld	(v_flags), a
v_decode:
	inc	hl			; フラグ
	inc	hl			; 映像の長さ
	inc	hl
	ld	c, 98h
	call	decode
	ld	a, (v_flags)
	bit	1, a			; F_MORE: このコマはまだ続く
	jr	nz, v_skip_audio
	ld	de, (v_frame)
	ld	(st_drawn), de
	ld	a, (g_blank)
	or	a
	call	nz, g_on		; 場面の最初のコマを描き終えた
v_skip_audio:
	ld	e, (hl)			; 音声を飛ばす
	inc	hl
	ld	d, (hl)
	inc	hl
	bit	7, d
	jp	nz, v_record		; 無音(データ無し)
	srl	d			; 2 サンプルで 1 バイト
	rr	e
	add	hl, de
	jp	v_record

play_end:
	ld	a, (g_active)
	or	a
	jp	nz, g_clipend
	ld	hl, 5AA5h
	ld	(st_magic), hl
pe_loop:
	call	pcm_poll		; 残りの音を鳴らし切る
	jr	pe_loop

bad_index:
	; 目次が読めない: 画面の周りを赤くして止まる
	ld	a, 9
	out	(99h), a
	ld	a, 87h
	out	(99h), a
	jr	$

; ---- 次のチャンクへ(映像の読み手)。HL = 8000h で返る。CY = 最後まで来て止める ----
video_next_chunk:
	ld	de, (v_chunk)
	inc	de
	call	chunk_in_range
	jr	c, vnc_set
	ld	a, (cfg_loop)
	or	a
	scf
	ret	z
	ld	a, (st_loops)
	inc	a
	ld	(st_loops), a
	ld	de, 0
vnc_set:
	ld	(v_chunk), de
	call	set_vbank
	ld	hl, 8000h
	or	a
	ret

; ---- 音声がこのコマ(v_frame)に来るまで待つ。遅れていればキーフレームまで飛ばす ----
frame_sync:
	ld	a, 1
	ld	(st_phase), a
	call	fs_body
	xor	a
	ld	(st_phase), a
	ret
fs_body:
	ld	a, (a_ended)
	or	a
	ret	nz			; 音が終わっていれば待たない
	call	pcm_poll
	ld	hl, (a_frame)
	ld	de, (v_frame)
	or	a
	sbc	hl, de			; 遅れ = 音声のコマ - 映像のコマ
	jp	m, fs_wait
	ld	a, h
	or	a
	jr	nz, fs_late
	ld	a, l
	or	a
	jr	nz, fs_late1
	ld	hl, (st_waits)		; ちょうど(または待った後)
	inc	hl
	ld	(st_waits), hl
	ret
fs_late1:
	cp	SKIP_LAG
	jr	nc, fs_late
	ld	hl, (st_late)
	inc	hl
	ld	(st_late), hl
	ret
fs_late:
	ld	hl, (st_late)
	inc	hl
	ld	(st_late), hl
	jp	try_skip
fs_wait:
	call	pcm_poll
	ld	a, (g_ev)
	or	a
	ret	nz
	ld	hl, (a_frame)
	ld	de, (v_frame)
	or	a
	sbc	hl, de
	jp	m, fs_wait
	ld	hl, (st_waits)
	inc	hl
	ld	(st_waits), hl
	ret

; ---- コマ飛ばし: 今の記録から先を下見して、音声のコマ以下で最も後のキーフレームを探す ----
try_skip:
	xor	a
	ld	(c_ok), a
	ld	hl, (v_chunk)
	ld	(w_chunk), hl
	ld	hl, (v_frame)
	dec	hl
	ld	(w_frame), hl
	ld	hl, (v_ptr)
ts_loop:
	call	pcm_poll
	ld	a, (hl)
	cp	0FFh
	jr	nz, ts_rec
	ld	de, (w_chunk)
	inc	de
	call	chunk_in_range
	jr	nc, ts_done
	ld	(w_chunk), de
	call	set_vbank
	ld	hl, 8000h
	jr	ts_loop
ts_rec:
	ld	c, a
	bit	2, a
	jr	nz, ts_next
	ld	de, (w_frame)
	inc	de
	ld	(w_frame), de
	push	hl
	ld	hl, (a_frame)
	or	a
	sbc	hl, de
	pop	hl
	jp	m, ts_done		; このコマはまだ先
	bit	0, c
	jr	z, ts_next
	ld	(c_ptr), hl		; キーフレーム: 候補にする
	ld	(c_frame), de
	ld	de, (w_chunk)
	ld	(c_chunk), de
	ld	a, 1
	ld	(c_ok), a
ts_next:
	inc	hl
	ld	e, (hl)
	inc	hl
	ld	d, (hl)
	inc	hl
	add	hl, de
	ld	e, (hl)
	inc	hl
	ld	d, (hl)
	inc	hl
	bit	7, d
	jr	nz, ts_loop
	srl	d			; 2 サンプルで 1 バイト
	rr	e
	add	hl, de
	jr	ts_loop
ts_done:
	ld	a, (c_ok)
	or	a
	jr	z, ts_restore
	ld	hl, (c_frame)
	ld	de, (v_frame)
	or	a
	sbc	hl, de
	jr	z, ts_restore		; 候補は今のコマ自身
	ex	de, hl			; DE = 飛ばすコマ数
	ld	hl, (st_skips)
	add	hl, de
	ld	(st_skips), hl
	ld	hl, (c_chunk)
	ld	(v_chunk), hl
	ld	hl, (c_frame)
	ld	(v_frame), hl
	ld	hl, (c_ptr)
	ld	(v_ptr), hl
ts_restore:
	ld	de, (v_chunk)
	jp	set_vbank

; ---- DE(チャンクの番号)< チャンク数 なら CY=1。DE は壊さない(A・HL は壊す)----
chunk_in_range:
	ld	hl, cfg_nchunks
	ld	a, e
	sub	(hl)
	inc	hl
	ld	a, d
	sbc	a, (hl)
	ret

; ---- チャンク DE をページ 2(映像)/ ページ 1(音声)の窓へ。バンク = チャンク + cfg_base(動画 1 本なら 2) ----
;   バンク番号の下位 8 ビットを 7000h / 6000h + (8 ビット目 × 100h) に書く(ASCII16 と ASCII16X の両方)
set_vbank:
	push	hl
	ld	hl, (cfg_base)
	add	hl, de
	ld	a, (cfg_map)
	or	a
	jr	nz, sv_ascii8
	ld	a, h
	and	01h
	or	70h
	ld	h, a
	ld	a, l
	ld	l, 0
	ld	(hl), a
	pop	hl
	ret
sv_ascii8:
	add	hl, hl
	ld	a, l
	pop	hl
	ld	(7000h), a
	inc	a
	ld	(7800h), a
	ret
; 目次のバンク(1 番)をページ 2 へ。A = 1 で返る
set_index_bank:
	ld	a, (cfg_map)
	or	a
	ld	a, 1
	jr	z, sib_16
	inc	a
	ld	(7000h), a
	inc	a
	ld	(7800h), a
	ld	a, 1
	ret
sib_16:
	ld	(7000h), a
	ret
set_abank:
	push	hl
	ld	hl, (cfg_base)
	add	hl, de
	ld	a, (cfg_map)
	or	a
	jr	nz, sa_ascii8
	ld	a, h
	and	01h
	or	60h
	ld	h, a
	ld	a, l
	ld	l, 0
	ld	(hl), a
	pop	hl
	ret
sa_ascii8:
	add	hl, hl
	ld	a, l
	pop	hl
	ld	(6000h), a
	inc	a
	ld	(6800h), a
	ret

; ============================================================================
;  1 コマの命令列を VDP へ。HL = 命令列、C = 98h。END の次で返る
;
;  速さのための作り(1 命令の手間がそのまま 1 コマの時間に効く。Z80 で作り始め、R800 でもそのまま速い)
;  ・PCM の見回りは、まず E6h と予定(E')だけをその場で比べ、時刻を過ぎていたときだけ pcm_poll を呼ぶ(POLL)
;  ・命令の種類は add a,a のキャリーと符号で分ける
;  ・16 バイト以下の LIT / RUN は、OUTI / OUT を 16 個並べた列の途中へ飛び込む(飛び先の下位バイトを書き換える)。
;    列は 256 バイト境界(D000h / D100h)に置き、n バイトなら下位 = 32 - 2n から始める
; ============================================================================
POLL	macro
	exx
	in	a, (0E6h)
	sub	e
	exx
	call	p, pcm_poll
	endm

decode:
	POLL
	ld	a, (hl)
	inc	hl
	add	a, a
	jr	c, d_hi			; 80h〜FFh
	jp	m, d_run_s		; 40h〜7Fh
					; 00h〜3Fh: LIT 短。A = 2(n-1)
	cp	32
	jr	nc, d_lit_s_big
	ld	e, a
	ld	a, 30
	sub	e
	ld	(d_lit_call + 1), a
d_lit_call:
	call	OUTI_CHAIN
	jp	decode
d_lit_s_big:
	rrca
	inc	a
	ld	e, a
	ld	d, 0
	call	lit_de
	jp	decode

d_run_s:				; 40h〜7Fh: RUN 短。A = 80h + 2(n-1)
	and	7Fh
	cp	32
	jr	nc, d_run_s_big
	ld	e, a
	ld	a, 30
	sub	e
	ld	(d_run_call + 1), a
	ld	a, (hl)
	inc	hl
d_run_call:
	call	OUT_CHAIN
	jp	decode
d_run_s_big:
	rrca
	inc	a
	ld	e, a
	ld	d, 0
	ld	a, (hl)
	inc	hl
	call	run_de
	jp	decode

d_hi:
	jp	m, d_ctl		; C0h〜FFh
	cp	40h
	jr	nc, d_run_l
					; 80h〜9Fh: LIT 長(100nnnnn nnnnnnnn)
	rrca
	ld	d, a
	ld	e, (hl)
	inc	hl
	inc	de
	call	lit_de
	jp	decode
d_run_l:				; A0h〜BFh: RUN 長(101nnnnn nnnnnnnn v)
	rrca
	and	1Fh
	ld	d, a
	ld	e, (hl)
	inc	hl
	inc	de
	ld	a, (hl)
	inc	hl
	call	run_de
	jp	decode

d_ctl:
	cp	84h
	jr	c, d_addr		; C0h・C1h
	jp	z, d_rep4		; C2h
	cp	86h
	jr	z, d_fill		; C3h
	cp	8Ch
	jp	c, d_addr2		; C4h・C5h
					; FFh = END: VDP の塗りが終わるのを待ってから返る
					; (次のコマが、まだ塗っている所へ書くと、後から塗りつぶされる)
d_end_wait:
	POLL
	in	a, (99h)		; S#2(R#15 は 2 のまま)
	rrca
	jr	c, d_end_wait		; CE = 1: まだ塗っている
	ret

d_fill:					; 11000011 x y w h v: HMMV で四角を塗る(x・w はバイト単位)
	POLL
	in	a, (99h)		; 前の塗りが終わるのを待つ
	rrca
	jr	c, d_fill
	ld	a, 36
	out	(99h), a
	ld	a, 80h + 17
	out	(99h), a		; R#17 = 36(ここから順に書く)
	ld	a, (cfg_shift)
	ld	b, a
	ld	a, (hl)			; x
	inc	hl
	call	f_dots
	ld	a, e
	out	(9Bh), a		; R#36 DX
	ld	a, d
	out	(9Bh), a		; R#37
	ld	a, (hl)			; y
	inc	hl
	out	(9Bh), a		; R#38 DY
	xor	a
	out	(9Bh), a		; R#39
	ld	a, (hl)			; w - 1
	inc	hl
	inc	a
	jr	nz, f_w
	ld	de, 256			; w = 256(SC12 の 1 行)
	jr	f_w2
f_w:
	call	f_dots
f_w2:
	ld	a, e
	out	(9Bh), a		; R#40 NX
	ld	a, d
	out	(9Bh), a		; R#41
	ld	a, (hl)			; h - 1
	inc	hl
	ld	e, a
	ld	d, 0
	inc	de
	ld	a, e
	out	(9Bh), a		; R#42 NY
	ld	a, d
	out	(9Bh), a		; R#43
	ld	a, (hl)			; v
	inc	hl
	out	(9Bh), a		; R#44 CLR
	xor	a
	out	(9Bh), a		; R#45 ARG
	ld	a, 0C0h
	out	(9Bh), a		; R#46 HMMV
	jp	decode

; A(バイト単位)をドットにして DE へ(B = 1 なら ×2。SC5 は 1 バイト = 2 ドット)
f_dots:
	ld	e, a
	ld	d, 0
	dec	b
	inc	b
	ret	z
	sla	e
	rl	d
	ret

d_addr:					; 1100000a llllllll hhhhhhhh。A = 80h + 2a
	and	02h
	add	a, a
	ld	e, a			; A16 を R#14 の bit2 へ
	ld	b, (hl)			; 下位
	inc	hl
	ld	a, (hl)			; 上位
	inc	hl
	ld	d, a
	rlca
	rlca
	and	03h			; A15・A14
	or	e
	out	(99h), a
	ld	a, 8Eh
	out	(99h), a		; R#14
	ld	a, b
	out	(99h), a
	ld	a, d
	and	3Fh
	or	40h
	out	(99h), a		; 書き込みの番地
	jp	decode

d_addr2:				; C4h d: 前に飛んだ番地 + d へ / C5h l h: 番地 h:l へ(高圧縮のときだけ使う。64KB まで)
	cp	88h
	ld	a, (hl)
	inc	hl
	jr	nz, da_abs
	ld	de, (u_addr)
	add	a, e
	ld	e, a
	jr	nc, da_set
	inc	d
	jr	da_set
da_abs:
	ld	e, a
	ld	d, (hl)
	inc	hl
da_set:
	ld	(u_addr), de
	ld	a, d
	rlca
	rlca
	and	03h
	out	(99h), a
	ld	a, 8Eh
	out	(99h), a		; R#14
	ld	a, e
	out	(99h), a
	ld	a, d
	and	3Fh
	or	40h
	out	(99h), a
	jp	decode

d_rep4:					; 11000010 l h p0 p1 p2 p3: 4 バイトの並びを (h:l)+1 回
	ld	e, (hl)
	inc	hl
	ld	d, (hl)
	inc	hl
	inc	de			; 0 は 65536 回(下のループは先に減らしてから見る)
rep4_loop:
	outi
	outi
	outi
	outi
	dec	hl
	dec	hl
	dec	hl
	dec	hl
	POLL
	dec	de
	ld	a, d
	or	e
	jr	nz, rep4_loop
	inc	hl
	inc	hl
	inc	hl
	inc	hl
	jp	decode

; ---- LIT: HL から DE バイトを VDP へ(16 バイトごとに PCM を見回る)----
lit_de:
	ld	a, d
	or	a
	jr	nz, lit_16
	ld	a, e
	cp	16
	jr	c, lit_tail
lit_16:
	ld	b, 16
	call	OUTI_CHAIN
	POLL
	ld	a, e
	sub	16
	ld	e, a
	jr	nc, lit_de
	dec	d
	jr	lit_de
lit_tail:
	or	a
	ret	z
	add	a, a
	neg
	add	a, 32
	ld	(lit_tail_jp + 1), a
lit_tail_jp:
	jp	OUTI_CHAIN		; 列の終わりの ret で lit_de の呼び手へ返る

; ---- RUN: A を DE 回 VDP へ ----
run_de:
	ld	b, a
rd_loop:
	ld	a, d
	or	a
	jr	nz, rd_16
	ld	a, e
	cp	16
	jr	c, rd_tail
rd_16:
	ld	a, b
	call	OUT_CHAIN
	POLL
	ld	a, e
	sub	16
	ld	e, a
	jr	nc, rd_loop
	dec	d
	jr	rd_loop
rd_tail:
	or	a
	ret	z
	add	a, a
	neg
	add	a, 32
	ld	(rd_tail_jp + 1), a
	ld	a, b
rd_tail_jp:
	jp	OUT_CHAIN

	include	"pcm.asm"
	include	"screen.asm"
	include	"unpack.asm"

main_end:
	if	main_end > 0CE00h
	.error	"本体が音声の表(CE00h〜)にかかっている"
	endif

; ---- 音声の 4 ビット圧縮を戻す表(256 バイト境界に 2 枚)----
	org	0CE00h
	include	"adpcm_table.asm"

; ---- 16 個並べた OUTI / OUT(98h),A。n バイト書くときは 下位 = 32 - 2n から入る ----
	org	0D000h
OUTI_CHAIN:
	rept	16
	outi
	endm
	ret
	org	0D040h			; 音声の 2 ビット圧縮を戻す表(下位 40h〜7Fh。1 枚目)
	include	"adpcm2_delta.asm"
	org	0D100h
OUT_CHAIN:
	rept	16
	out	(98h), a
	endm
	ret
	org	0D140h			; 2 枚目
	include	"adpcm2_next.asm"

	org	0D200h
	include	"game.asm"
game_end:
	if	game_end > VARS
	.error	"game.asm が変数(E000h〜)にかかっている"
	endif
