; ============================================================================
;  pcm.asm — PCM の出力(MSX turbo R 内蔵 PCM)。★差し替える場所はこのファイルだけ
;
;  ポート(ZeroNoHoukouR src/core/pcm.s の調べと同じ)
;    A4h 書込 : サンプル値(8 ビット符号なし、中心 80h)
;    A5h 書込 : bit0 BUFF(1 = 次の 15.7kHz の刻みで D/A へ出す) / bit1 MUTE(1 = 鳴らす。0 にすると PSG も FM も消える)
;    E6h 読込 : システムタイマの下位 8 ビット(1 カウント 3.911µs = 3.579545MHz / 14)
;
;  時刻の取り方
;    A4h の 2 ビットのカウンタは、A4h に書くと 0 に戻るので使わない。システムタイマ(E6h)の下位 8 ビットと、
;    次に出す予定の時刻(8.8 の固定小数点。整数部は E'、小数部は D')を比べる。予定は「前の予定 + 間隔」で
;    進めるので、出すのが遅れても音の速さは変わらない(遅れた分は次で詰める)。
;    下位 8 ビットだけで比べるので、見回りの間が 128 カウント(500µs)を超えると時刻を取り違える。
;    再生ツールは命令 1 つごと・書き込み 16 バイトごとに見回る(main.asm の POLL)。
;
;  レジスタ(裏のレジスタを PCM 専用に使う。再生中はずっと割込み禁止)
;    B'  = 1 サンプルの間隔の整数部(カウント)   C' = 間隔の小数部
;    E'  = 次の予定の整数部(下位 8 ビット)      D' = 予定の小数部
;    HL' = 次に読む音声のバイトの番地(ページ 1 = 4000h〜7FFFh の窓。音声用のバンク)
;          無音の記録では、ただの数え役(番地には意味が無い)
;
;  音声は 1 サンプル 4 ビットの圧縮(msxvideo/adpcm.py)。鳴らす直前に 1 つずつ戻す。
;    添字 = いまの行 × 16 + 符号、音 += ADPCM_DELTA[添字]、行 × 16 = ADPCM_NEXT[添字]
;    1 バイトに 2 サンプル(上位 4 ビットが先)。記録のサンプル数は必ず偶数なので、記録の頭はいつも上位から。
;    いまの音・行・上位下位のどちらかは、書き換えた即値で持つ(pp_pred・pp_row・pp_sel)。
;    クリップの頭と、先頭へ戻ったときに初めの値(80h・0)へ戻す(adpcm_reset)。
;
;  2 ビットの圧縮(a_two = 1)では 1 バイトに 4 サンプル(上位が先)。表は別の 2 枚(D040h・D140h)で、
;  「行 × 16」の代わりに「40h + 行 × 4」を持つ。取り出し方だけが違うので、pp_sel の飛び先を順に替える。
;
;  1 サンプルの手間を減らすため(8kHz では 1 秒に 8000 回通る。Z80 モードだと時間の 3〜4 割を食った)、
;  記録の終わりは「HL' が終わりの番地になったか」を、書き換えた即値との比較で見る(pp_end_lo / pp_end_hi)。
;  無音の記録・鳴り終わった後は、out (A4h),a を jr $+2 に書き換えて出さない(pp_out)。
;
;  音声の読み手(audio_next_record)は、映像の読み手とは別に記録を順に読む。音声が先に次のチャンクへ
;  進んでも映像はそのまま読めるよう、音声はページ 1、映像はページ 2 の窓を使う。
;  a_frame(いま鳴っているコマの番号)が、映像を出す時刻の基準になる。
; ============================================================================

OP_OUTN	equ	0D3h			; out (n),a
OP_JR	equ	018h			; jr e

; ---- 見回り: 予定の時刻を過ぎていたらサンプルを出す。表のレジスタと AF は壊さない ----
pcm_poll:
	ex	af, af'
	exx
pp_loop:
	in	a, (0E6h)
	sub	e
	jp	m, pp_done		; まだ予定の時刻になっていない
	ld	a, d			; 予定 += 間隔(8.8)
	add	a, c
	ld	d, a
	ld	a, e
	adc	a, b
	ld	e, a
pp_sel:
	jr	pp_high			; ★書き換える: 下位 4 ビットの番なら飛び先が pp_low
pp_high:
	ld	a, pp_low - pp_high
	ld	(pp_sel + 1), a
	ld	a, (hl)
	rrca
	rrca
	rrca
	rrca
	jr	pp_code
pp_low:
	xor	a
	ld	(pp_sel + 1), a
	ld	a, (hl)
	inc	hl
pp_code:
	and	0Fh
pp_row:
	or	0			; ★書き換える: いまの行 × 16
	push	hl
	ld	l, a
pp_tab:
	ld	h, ADPCM_DELTA / 256	; ★書き換える: 2 ビットなら ADPCM2_DELTA のページ
pp_pred:
	ld	a, 80h			; ★書き換える: いまの音
	add	a, (hl)
	ld	(pp_pred + 1), a
pp_out:
	out	(0A4h), a		; ★書き換える: 無音のときは jr $+2(18h 00h)
	inc	h			; ADPCM_NEXT
	ld	a, (hl)
	ld	(pp_row + 1), a
	pop	hl
	ld	a, l
pp_end_lo:
	cp	0			; ★書き換える: 記録の終わりの番地の下位
	jr	nz, pp_loop
	ld	a, h
pp_end_hi:
	cp	0			; ★書き換える: 上位
	jr	nz, pp_loop
	call	audio_next_record
	jr	pp_loop
pp_done:
pp_hook:
	jr	pp_ret			; ★書き換える: SC3 のずらし表示では nop にして下の call を通す。ゲームでは飛び先を pp_game にする
	call	shift_tick
pp_ret:
	exx
	ex	af, af'
	ret

; ---- 2 ビットの 4 つの番 ----
pp_q0:
	ld	a, pp_q1 - pp_high
	ld	(pp_sel + 1), a
	ld	a, (hl)
	rlca
	rlca
	jr	pp_code2
pp_q1:
	ld	a, pp_q2 - pp_high
	ld	(pp_sel + 1), a
	ld	a, (hl)
	rrca
	rrca
	rrca
	rrca
	jr	pp_code2
pp_q2:
	ld	a, pp_q3 - pp_high
	ld	(pp_sel + 1), a
	ld	a, (hl)
	rrca
	rrca
	jr	pp_code2
pp_q3:
	ld	a, pp_q0 - pp_high
	ld	(pp_sel + 1), a
	ld	a, (hl)
	inc	hl
pp_code2:
	and	03h
	jp	pp_row
	if	pp_q3 - pp_high > 127
	.error	"pp_sel の飛び先が遠すぎる"
	endif

; ゲームのとき(pp_hook の飛び先をここへ書き換える)。game_tick は垂直帰線(4ms 以上)を見つければよいので、
; 毎回は呼ばず、音声の番地で 8 バイト(16 サンプル)のうち 2 バイトのときだけ呼ぶ(11025Hz で 1.5ms ごと)。
; 1 回の見回りで 4 個までまとめて進んでも飛び越さない。毎回呼ぶと描くのが約 3% 遅くなった
;(2 ビットでは 1 バイトが 4 サンプルなので、4 バイトのうち 2 バイトのとき)
pp_game:
	ld	a, l
pp_every:
	and	06h			; ★書き換える: 2 ビットなら 02h
	call	z, game_tick
	exx
	ex	af, af'
	ret

; ---- 音声の読み手を次の記録へ進める(裏のレジスタで呼ぶ)----
;   B'C'D'E' は壊さない。HL' は次に読むサンプル(無音なら数え役の 0)になる。
;   サンプル数 0 の記録(分けたコマの途中など)は読み飛ばす
audio_next_record:
	ld	a, (a_ended)
	or	a
	ret	nz			; 鳴り終わった後(HL' が一周したときに来る)
	push	bc
	push	de
	ld	hl, (a_next)
anr_loop:
	ld	a, (hl)
	cp	0FFh
	jr	z, anr_chunk_end
	ld	(a_flags), a
	inc	hl
	ld	c, (hl)			; 映像の長さ
	inc	hl
	ld	b, (hl)
	inc	hl
	add	hl, bc			; 映像を飛ばす
	ld	c, (hl)			; 音声の長さ(bit15 = 無音)
	inc	hl
	ld	b, (hl)
	inc	hl
	ld	a, (a_flags)
	and	F_CONT
	jr	nz, anr_counted
	ld	de, (a_frame)		; 新しいコマの音声に入った
	inc	de
	ld	(a_frame), de
	ld	a, 1
	ld	(u_due), a		; 高圧縮を戻している途中なら、描く側へ譲る(unpack.asm)
anr_counted:
	bit	7, b
	jr	nz, anr_silent
	srl	b			; データ: 2 サンプルで 1 バイト
	rr	c
	ld	a, b			; 0 なら次の記録へ
	or	c
	jr	z, anr_loop
	ld	a, OP_OUTN		; out (A4h),a に戻す
	ld	(pp_out), a
	ld	a, 0A4h
	ld	(pp_out + 1), a
	ld	d, h			; 終わり = 先頭 + バイト数 = 次の記録
	ld	e, l
	ex	de, hl
	add	hl, bc
	ld	(a_next), hl
	ex	de, hl			; HL = 先頭、DE = 終わり
	jr	anr_set_end
anr_silent:
	res	7, b
	srl	b			; 音があるときと同じ進み方で数える(2 サンプルで 1)
	rr	c
	ld	a, b
	or	c
	jr	z, anr_loop		; 無音で 0 サンプル: データは無いので HL はもう次の記録
	ld	(a_next), hl
	call	pp_mute			; 出さない(D/A は 80h のまま)
	out	(0A4h), a
	ld	d, b			; 数え役: HL = 0 から BC まで
	ld	e, c
	ld	hl, 0
anr_set_end:
	ld	a, e
	ld	(pp_end_lo + 1), a
	ld	a, d
	ld	(pp_end_hi + 1), a
	pop	de
	pop	bc
	ret
anr_chunk_end:
	ld	de, (a_chunk)
	inc	de
	call	chunk_in_range		; DE < チャンク数 なら CY=1
	jr	c, anr_bank
	ld	a, (cfg_loop)
	or	a
	jr	z, anr_end
	call	adpcm_reset
	ld	de, 0			; ループ: 先頭のチャンクへ
anr_bank:
	ld	(a_chunk), de
	call	set_abank
	ld	hl, 4000h
	jp	anr_loop
anr_end:
	ld	a, 1			; 鳴り終わった
	ld	(a_ended), a
	call	pp_mute
	pop	de
	pop	bc
	ret

; ---- 圧縮を戻す状態を初めの値にする(A だけ壊す)----
adpcm_reset:
	ld	a, 80h
	ld	(pp_pred + 1), a
	ld	a, (a_two)
	or	a
	jr	nz, ar_two
	ld	(pp_sel + 1), a
	ld	(pp_row + 1), a
	ld	a, ADPCM_DELTA / 256
	ld	(pp_tab + 1), a
	ld	a, 06h
	ld	(pp_every + 1), a
	ret
ar_two:
	ld	a, pp_q0 - pp_high
	ld	(pp_sel + 1), a
	ld	a, 40h
	ld	(pp_row + 1), a
	ld	a, ADPCM2_DELTA / 256
	ld	(pp_tab + 1), a
	ld	a, 02h
	ld	(pp_every + 1), a
	ret

; ---- out (A4h),a を jr $+2 に書き換え、D/A を中心(80h)にする ----
pp_mute:
	ld	a, OP_JR
	ld	(pp_out), a
	xor	a
	ld	(pp_out + 1), a
	ld	a, 80h
	out	(0A4h), a
	ret

; ---- 再生の前の準備: 音声の読み手を先頭へ置き、鳴らし始める ----
pcm_start:
	call	adpcm_reset
	ld	de, 0
	ld	(a_chunk), de
	call	set_abank
	ld	hl, 0FFFFh
	ld	(a_frame), hl
	ld	hl, 4000h
	ld	(a_next), hl
	xor	a
	ld	(a_ended), a
	ld	a, 03h			; BUFF=1、MUTE 解除、D/A
	out	(0A5h), a
	ld	a, 80h
	out	(0A4h), a
	exx
	call	audio_next_record
	ld	bc, (cfg_period)	; C = 小数部、B = 整数部
	in	a, (0E6h)		; 最初のサンプルは今すぐ
	ld	e, a
	ld	d, 0
	exx
	ret
