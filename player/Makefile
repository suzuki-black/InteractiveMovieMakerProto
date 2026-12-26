# 再生ツールのビルド(pasmo)
#   make              build/player.bin を作る
#   make PASMO=/path/to/pasmo
PASMO ?= pasmo

all: build/player.bin

build/main.bin: src/main.asm src/pcm.asm src/adpcm_table.asm src/screen.asm src/game.asm
	@mkdir -p build
	cd src && $(PASMO) --bin main.asm ../build/main.bin ../build/main.sym

build/player.bin: src/boot.asm build/main.bin
	cd src && $(PASMO) --bin boot.asm ../build/player.bin ../build/boot.sym

clean:
	rm -f build/*.bin build/*.sym

.PHONY: all clean
