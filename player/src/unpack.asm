; ============================================================================
;  unpack.asm — 映像の高圧縮(LZ + ハフマン符号)を戻しながら再生する。形は docs/format.md 2.5、作るのは msxvideo/lz.py
;
;  コマの命令列を、描く時刻より前に RAM へ戻しておき、decode はそこから読む。
;  戻した命令列は、マッパー RAM の区画 4〜11(128KB)を輪にして残し、前のコマの命令列を写す元にする。
;    ・区画 0〜3 は BIOS と再生ツール。RAM 256KB の機械の区画 12〜15 は R800 の DRAM モードで使えない。
;    ・ページ 0(0000h〜3FFFh)に区画を見せる。1 記録は区画をまたがない。
;    ・よその区画から写すときは、64 バイトずつページ 3 の置き場(u_bounce)を経由する。
;
;  戻す側(co_main)は専用のスタックを持ち、描く側(p_loop)が時刻を待つ間だけ動く。
;  音が次のコマに入ると、戻す途中でも描く側へ譲る(up_poll)。戻し終えた記録は 7 つまで貯める(q_tab)。
;  重いコマが続いても、軽いコマの間に貯めた分で間に合わせるため。
;  コマは飛ばさない(次のコマが前の命令列を写すので飛ばせない)。遅れたら、待たずに描いて追いつく。
;
;  戻す側のレジスタ: HL = ROM の読む位置、C = ビットの残り(目印の 1 つき)、IX = 書く位置
;  音を途切れさせないため、数バイトごと・写す 64 バイト以下ごとに PCM を見回る(UPOLL)。
; ============================================================================

v_pack		equ	VARS + 98h	; 1: 0 = 圧縮なし、1 = lz、2 = lzh(文字もハフマン符号)
a_two		equ	VARS + 99h	; 1: 1 = 音声が 2 ビット
u_due		equ	VARS + 9Ah	; 1: 1 = 音が次のコマに入った(pcm.asm が書く)
u_seg		equ	VARS + 9Bh	; 1: 戻す側が書いている区画(4〜11)
u_dst		equ	VARS + 9Ch	; 2: 次に書く位置
u_ptr		equ	VARS + 9Eh	; 2: 戻した命令列の頭
u_rec		equ	VARS + 0A0h	; 2: 記録の映像の次(音声の長さの欄)
u_dist		equ	VARS + 0A2h	; 3: 最後に使った距離(17 ビット)
u_node		equ	VARS + 0A5h	; 1: 木を作るときの、次の節の番号
u_addr		equ	VARS + 0A6h	; 2: 最後に飛んだ VRAM の番地(C4h・C5h)
u_leaf		equ	VARS + 0A8h	; 1: 木を作るときの、次の文字の番号
u_end		equ	VARS + 0A9h	; 1: 1 = 最後の記録まで戻した
q_count		equ	VARS + 0AAh	; 1: 貯まっている記録の数(描いている最中の 1 つを含む)
q_in		equ	VARS + 0ABh	; 1: 次に入れる所(0〜7)
q_out		equ	VARS + 0ACh	; 1: 次に出す所
co_sp		equ	VARS + 0AEh	; 2: 戻す側のスタック
main_sp		equ	VARS + 0B0h	; 2: 描く側のスタック
q_tab		equ	VARS + 0C0h	; 4 × 8: フラグ、区画、命令列の頭 2

U_FIRST	equ	4			; 最初の区画
Q_MAX	equ	7
U_LEN	equ	0E8h			; 長さの木。+00h = 0 の子、+80h = 1 の子。bit7 = 葉で、下の 7 ビットが記号
U_OFF	equ	0E9h			; 距離の木
U_TOK	equ	0EAh			; 文字・写しの木(lzh だけ)
U_MAP	equ	0EBh			; +80h〜: 文字の木の番号 → 文字
u_bounce equ	0EB00h			; 64 バイト
CO_STACK equ	0EF00h			; 戻す側のスタックの底(下へ 700 バイトあまり。main のスタックは F08Eh から)
U_EOB	equ	34			; 距離の記号のうち、記録の終わり
T_NEW	equ	125			; 文字の木の番号: 新しい距離で写す(126 = 前と同じ距離、127 = 木に無い文字)
F_SEG	equ	3			; 記録のフラグの bit3: 次の区画の頭から書く

GETBIT	macro				; 次の 1 ビットを CY へ(C・HL・フラグだけ使う)
	local	gb1
	sla	c
	jr	nz, gb1
	ld	c, (hl)
	inc	hl
	rl	c
gb1:
	endm

UPOLL	macro				; PCM の見回り。描く側へ譲ることがある(A だけ壊す)
	exx
	in	a, (0E6h)
	sub	e
	exx
	call	p, up_poll
	endm

WALK	macro				; 木(D = ページ)をたどる。A = 記号 × 2、E = 80h + 記号
	local	wk1, wk2
	ld	e, 0
wk1:
	GETBIT
	jr	nc, wk2
	set	7, e
wk2:
	ld	a, (de)
	ld	e, a
	add	a, a
	jr	nc, wk1
	endm

; ---- ページ 0 を RAM にする(画面の初期化が済んで、BIOS を呼ばなくなってから)----
ram_page0:
	in	a, (0A8h)
	ld	b, a
	rlca
	rlca
	and	03h			; ページ 3 と同じ基本スロット
	ld	c, a
	ld	a, b
	and	0FCh
	or	c
	out	(0A8h), a
	ld	a, (0FFFFh)
	cpl
	ld	b, a
	rlca
	rlca
	and	03h			; ページ 3 と同じ拡張スロット
	ld	c, a
	ld	a, b
	and	0FCh
	or	c
	ld	(0FFFFh), a
	ret

; ---- A = 圧縮の種類(bit0-1 映像: 0 なし・1 lz・2 lzh、bit2 音声 2 ビット)。クリップごとに呼ぶ ----
pack_setup:
	ld	b, a
	rrca
	rrca
	and	01h
	ld	(a_two), a
	ld	a, b
	and	03h
	ld	(v_pack), a
	cp	2
	ld	hl, up_lzh
	jr	z, ps_kind
	ld	hl, up_lz
ps_kind:
	ld	(up_next + 1), hl
	ret

; ============================================================================
;  描く側
; ============================================================================
p_play:
	xor	a
	ld	(u_end), a
	ld	(u_due), a
	ld	(q_count), a
	ld	(q_in), a
	ld	(q_out), a
	ld	hl, 0
	ld	(u_addr), hl
	ld	a, U_FIRST
	ld	(u_seg), a
	ld	hl, co_main
	ld	(CO_STACK - 2), hl
	ld	hl, CO_STACK - 10	; co_resume が取り出す 4 組の下
	ld	(co_sp), hl
	; 最初の記録を戻してから音を始める(頭のコマが遅れないように)。その間は、音を出さずに見回りだけ動かす
	ld	a, 1
	ld	(a_ended), a
	call	pp_mute
	exx
	ld	bc, (cfg_period)
	in	a, (0E6h)
	ld	e, a
	exx
p_prime:
	call	co_resume
	ld	a, (q_count)
	or	a
	jr	nz, p_primed
	ld	a, (u_end)
	or	a
	jr	z, p_prime
p_primed:
	ld	hl, 0
	ld	(g_tick), hl		; 指示の時刻は音の始まりから数える
	call	pcm_start
p_loop:
	ld	a, (g_ev)		; 場面が変わる(ゲームのときだけ)
	or	a
	jp	nz, g_enter
	ld	a, (q_count)
	or	a
	jr	nz, p_have
	ld	a, (u_end)
	or	a
	jp	nz, play_end
	call	co_resume
	jr	p_loop
p_have:
	call	q_entry
	ld	(v_flags), a
	bit	2, a			; F_CONT: 前の記録の続き(同じコマ)
	jr	nz, p_draw
	ld	hl, (v_frame)
	inc	hl
	ld	(v_frame), hl
p_sync:					; 試験はここで VRAM(= 前のコマ)を見る
	ld	hl, st_late
	call	p_early
	jr	nc, p_count		; もう音が来ている
p_wait:
	call	pcm_poll
	ld	a, (g_ev)
	or	a
	jp	nz, g_enter
	call	p_early
	jr	nc, p_waited
	ld	a, (q_count)		; 待つ間に、先の記録を戻す
	cp	Q_MAX
	jr	nc, p_wait
	ld	a, (u_end)
	or	a
	jr	nz, p_wait
	call	co_resume
	jr	p_wait
p_waited:
	ld	hl, st_waits
p_count:
	inc	(hl)
	jr	nz, p_count2
	inc	hl
	inc	(hl)
p_count2:
	ld	hl, (st_frames)
	inc	hl
	ld	(st_frames), hl
	call	q_entry
p_draw:					; HL = 表の区画の欄
	ld	a, (hl)
	inc	hl
	out	(0FCh), a
	ld	a, (hl)
	inc	hl
	ld	h, (hl)
	ld	l, a
	ld	c, 98h
	call	decode
	ld	a, (u_seg)		; 戻す側の区画へ
	out	(0FCh), a
	ld	hl, q_count
	dec	(hl)
	ld	hl, q_out
	ld	a, (hl)
	inc	a
	and	07h
	ld	(hl), a
	ld	a, (v_flags)
	bit	1, a			; F_MORE: このコマはまだ続く
	jp	nz, p_loop
	ld	hl, (v_frame)
	ld	(st_drawn), hl
	ld	a, (g_blank)
	or	a
	call	nz, g_on		; 場面の最初のコマを描き終えた
	jp	p_loop

; 次に出す記録。A = フラグ、HL = 区画の欄
q_entry:
	ld	a, (q_out)
	add	a, a
	add	a, a
	add	a, q_tab & 0FFh
	ld	l, a
	ld	h, q_tab / 256
	ld	a, (hl)
	inc	hl
	ret

; CY = 音声がまだこのコマ(v_frame)に来ていない。鳴り終わっていれば CY = 0。HL は壊さない
p_early:
	xor	a
	ld	(u_due), a
	ld	a, (a_ended)
	or	a
	ret	nz
	push	hl
	ld	hl, (a_frame)
	ld	de, (v_frame)
	or	a
	sbc	hl, de
	add	hl, hl			; 差の符号を CY へ
	pop	hl
	ret

; ============================================================================
;  戻す側
; ============================================================================
co_resume:				; 描く側から: 続きを動かす
	ld	(main_sp), sp
	ld	sp, (co_sp)
	pop	ix
	pop	de
	pop	bc
	pop	hl
	ret
up_poll:
	call	pcm_poll
	ld	a, (u_due)
	or	a
	jr	nz, co_yield
	ld	a, (g_ev)
	or	a
	ret	z
co_yield:				; 戻す側から: 描く側へ譲る
	push	hl
	push	bc
	push	de
	push	ix
	ld	(co_sp), sp
	ld	sp, (main_sp)
	ret

co_main:
	ld	a, (u_seg)
	out	(0FCh), a
	ld	hl, 8000h
cm_record:
	ld	a, (hl)
	cp	0FFh
	jr	nz, cm_ok
	call	video_next_chunk	; CY = 最後まで来た(止める設定)。HL = 8000h
	jr	nc, cm_record
	ld	a, 1
	ld	(u_end), a
cm_stop:
	call	co_yield
	jr	cm_stop
cm_ok:
	ld	a, (q_count)
	cp	Q_MAX
	jr	c, cm_room
	call	co_yield
	jr	cm_ok
cm_room:
	push	hl
	call	unpack
	pop	hl
	ld	b, (hl)			; フラグ
	ld	a, (q_in)
	ld	c, a
	add	a, a
	add	a, a
	add	a, q_tab & 0FFh
	ld	l, a
	ld	h, q_tab / 256
	ld	(hl), b
	inc	hl
	ld	a, (u_seg)
	ld	(hl), a
	inc	hl
	ld	de, (u_ptr)
	ld	(hl), e
	inc	hl
	ld	(hl), d
	ld	a, c
	inc	a
	and	07h
	ld	(q_in), a
	ld	hl, q_count
	inc	(hl)
	ld	hl, (u_rec)
	ld	e, (hl)			; 音声を飛ばす
	inc	hl
	ld	d, (hl)
	inc	hl
	bit	7, d
	jr	nz, cm_next
	srl	d
	rr	e
	add	hl, de
cm_next:
	call	co_yield
	jr	cm_record

; ---- HL = 記録の頭(ページ 2)。u_ptr に戻した命令列の頭、u_rec に記録の続きの位置を置く ----
unpack:
	ld	b, (hl)
	inc	hl
	ld	e, (hl)
	inc	hl
	ld	d, (hl)
	inc	hl
	ex	de, hl
	add	hl, de
	ld	(u_rec), hl
	ex	de, hl
	ld	ix, (u_dst)
	ld	a, b
	and	01h + (1 << F_SEG)	; キーフレームも、次の区画の頭から
	ld	a, (u_seg)
	jr	z, up_same
	inc	a
	cp	U_FIRST + 8
	jr	c, up_seg
	ld	a, U_FIRST
up_seg:
	ld	ix, 0
	ld	(u_seg), a
	out	(0FCh), a
up_same:
	ld	(u_ptr), ix
	; いまの区画の頭の通し番地(17 ビット)を、下の引き算に埋める
	sub	U_FIRST
	ld	e, a
	rrca
	rrca
	and	0C0h
	ld	(uc_base + 1), a
	ld	a, e
	rrca
	rrca
	and	01h
	ld	(uc_top + 1), a
	ld	c, 80h			; ビットの残りなし
	bit	0, b
	call	nz, up_trees
up_next:
	jp	up_lz			; ★書き換える: up_lz / up_lzh

up_lz:					; 0 = 文字 / 10 = 新しい距離 / 11 = 前と同じ距離
	UPOLL
	rept	4
	GETBIT
	jr	c, up_lz_copy
	ld	a, (hl)
	inc	hl
	ld	(ix + 0), a
	inc	ix
	endm
	jr	up_lz
up_lz_copy:
	GETBIT
	jp	c, up_len
	jp	up_new

up_escape:				; 木に無い文字
	ld	a, (hl)
	inc	hl
	ld	(ix + 0), a
	inc	ix
up_lzh:
	UPOLL
	rept	3
	ld	d, U_TOK
	WALK
	cp	T_NEW * 2
	jr	nc, up_special
	inc	d			; U_MAP
	ld	a, (de)
	ld	(ix + 0), a
	inc	ix
	endm
	jp	up_lzh
up_special:
	jr	z, up_new
	cp	T_NEW * 2 + 2
	jr	nz, up_escape
	jr	up_len

up_end:
	ld	(ix + 0), 0FFh		; END は記録に入っていない
	inc	ix
	ld	(u_dst), ix
	ret

; ---- 写す: 距離(新しいときだけ)と長さ ----
up_new:
	ld	d, U_OFF
	WALK
	cp	U_EOB * 2
	jr	z, up_end
	rrca
	call	slot_value
	ld	(u_dist), a
	ld	(u_dist + 1), de
up_len:
	ld	d, U_LEN
	WALK
	rrca
	call	slot_value		; A = 長さ(1〜255)
	push	hl
	push	bc
	ld	b, a			; B = 残りの長さ
	; 元の通し番地 = いまの番地 - 距離
	push	ix
	pop	hl
	ld	a, h
uc_base:
	or	0			; ★書き換える: いまの区画の頭の、通し番地の上位
	ld	h, a
	ld	de, (u_dist)
	or	a
	sbc	hl, de
	ld	de, (u_dist + 2)
uc_top:
	ld	a, 0			; ★書き換える: 同じく 17 ビット目
	sbc	a, e
	push	ix
	pop	de
	and	01h
	rlca
	rlca
	ld	c, a
	ld	a, h
	rlca
	rlca
	and	03h
	or	c
	add	a, U_FIRST		; A = 元の区画
	res	7, h
	res	6, h
	ld	c, a
	ld	a, (u_seg)
	cp	c
	jr	nz, up_far
up_near:				; 同じ区画: そのまま写す(重なりは前から 1 バイトずつなので正しい)
	UPOLL
	ld	a, b
	cp	33
	jr	c, un_last
	sub	32
	ld	bc, 32
	ldir
	ld	b, a
	jr	up_near
un_last:
	ld	c, a
	ld	b, 0
	ldir
up_copied:
	push	de
	pop	ix
	pop	bc
	pop	hl
	jp	up_next

up_far:					; よその区画 C から
	ld	a, c
	ld	(uf_seg + 1), a
uf_loop:
	UPOLL
	ld	a, b
	cp	65
	jr	c, uf_n
	ld	a, 64
uf_n:
	ld	c, a			; C = 今回の数
	ld	a, b
	sub	c
	push	af			; 残り(Z = これで終わり)
	ld	b, 0
	push	bc
	push	de
uf_seg:
	ld	a, 0			; ★書き換える
	out	(0FCh), a
	ld	de, u_bounce
	ldir
	ld	a, (u_seg)
	out	(0FCh), a
	pop	de
	pop	bc
	push	hl
	ld	hl, u_bounce
	ldir
	pop	hl
	pop	af
	ld	b, a
	jr	nz, uf_loop
	jr	up_copied

; ---- 記号 A → 値 D:E:A(17 ビット)。0〜3 はそのまま。4 からは (2 + 下位ビット) の後ろに (A / 2 - 1) ビット ----
;   8 ビットより多く続くときは、下の 8 ビットをバイトのまま読む
slot_value:
	ld	de, 0
	cp	4
	ret	c
	srl	a
	dec	a
	ld	b, a
	ld	a, 1
	rla				; 2 + 下位ビット(srl の CY)
	ld	e, a
	ld	a, b
	cp	9
	jr	nc, sv_long
sv_bits:
	GETBIT
	rl	e
	rl	d
	djnz	sv_bits
	ld	a, e
	ld	e, d
	ld	d, 0
	ret
sv_long:
	sub	8
	ld	b, a
sv_high:
	GETBIT
	rl	e
	rl	d
	djnz	sv_high
	ld	a, (hl)
	inc	hl
	ret

; ---- 木を読む。前から順に「1 = 葉 + 記号 9 ビット / 0 = 節(0 の子、1 の子が続く)」。根は書いていない ----
;   文字の木では、記号 0〜255 = 文字(出た順に番号を付けて U_MAP に置く)、256〜 = 番号 T_NEW〜
up_trees:
	ld	d, U_LEN
	call	tree
	ld	d, U_OFF
	call	tree
	ld	a, (v_pack)
	cp	2
	ret	nz
	ld	d, U_TOK
tree:
	ld	a, 1
	ld	(u_node), a
	ld	a, 80h
	ld	(u_leaf), a
	ld	e, 0
tr_node:				; 節 E の子を 2 つ読む
	push	de
	call	tr_child
	pop	de
	set	7, e
tr_child:				; DE = 子の番号を書く所
	UPOLL
	GETBIT
	jr	c, tr_leaf
	ld	a, (u_node)
	ld	(de), a
	ld	e, a
	inc	a
	ld	(u_node), a
	jr	tr_node
tr_leaf:
	GETBIT
	rla				; bit0 = 1: 写しの記号
	ld	(tl_special + 1), a
	ld	b, 8
tl_bit:
	GETBIT
	rla
	djnz	tl_bit
	ld	b, a
tl_special:
	ld	a, 0			; ★書き換える
	rrca
	ld	a, b
	jr	c, tl_copy
	ld	a, d
	cp	U_TOK
	ld	a, b
	jr	nz, tl_put
	ld	a, (u_leaf)		; 文字: 番号を付ける
	ld	(de), a
	ld	e, a
	inc	a
	ld	(u_leaf), a
	inc	d
	ld	a, b
	ld	(de), a
	ret
tl_copy:
	add	a, T_NEW
tl_put:
	or	80h
	ld	(de), a
	ret
