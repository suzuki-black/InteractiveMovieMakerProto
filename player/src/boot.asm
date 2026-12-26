; ============================================================================
;  boot.asm — ROM の頭(バンク 0、4000h〜)。本体(main.bin)を RAM の C000h へ写して飛ぶ
;  本体は RAM で動かす: ページ 1 と 2 の両方をデータの窓(音声・映像)に使うため
; ============================================================================
RAMBASE	equ	0C000h
CFG_MAP	equ	0E03Ch			; main.asm の cfg_map

	org	4000h
	db	"AB"			; ROM のヘッダ(自動起動)
	dw	boot			; INIT
	dw	0, 0, 0, 0, 0, 0
	db	"MSXVPLAY"		; 再生ツールの印(msxvideo pack が見る)
rom_map:
	db	0			; 4018h: 1 = ASCII8 の ROM(msxvideo pack / game が書き換える)
boot:
	di
	ld	hl, payload
	ld	de, RAMBASE
	ld	bc, payload_end - payload
	ldir
	ld	a, (rom_map)
	ld	(CFG_MAP), a
	jp	RAMBASE
payload:
	incbin	"../build/main.bin"
payload_end:
	if	payload_end > 8000h
	.error	"再生ツールが 16KB を超えた"
	endif
