# MSX 動画変換・再生ツール
#   make player        再生ツール(player/build/player.bin)をビルド
#   make test          変換ツールの自動テスト(PC だけ)
#   make rom SRC=動画.mp4 MODE=sc5  動画 1 本を変換して dist/<動画>_<MODE>.rom を作る
#   make check SRC=動画.mp4 MODE=sc5  openMSX(ヘッドレス、RAM 256KB の turbo R)で確かめる
#   make game          台本 games/demo/game.toml から dist/game_demo.rom を作る(GAME=名前 で games/<名前>)
#   make game-check    openMSX でキーを送り込んで、場面の進み方を確かめる(GAME=main で本編)
#   make compare SRC=動画.mp4  4 モードを openMSX で録画して、元の動画と並べた dist/compare_<動画>.mp4 を作る
PASMO  ?= pasmo
PYTHON ?= $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)
MODE   ?= sc5
# 元動画(24fps、音 11025Hz)を openMSX で測って、コマを飛ばさずに出せた fps(docs/性能.md 1.1・1.2)
FPS_sc3  = 24
FPS_sc3s = 24
FPS_sc4  = 12
FPS_sc5  = 6
FPS_sc12 = 2
FPS    ?= $(FPS_$(MODE))
SRC    ?=
NAME   ?= $(basename $(notdir $(SRC)))
RAM    ?= 256
# 比較動画に付ける音(例: COMPARE_AUDIO="--audio 3" で SC5 を openMSX で鳴らした音)。既定は音なし
COMPARE_AUDIO ?=

player:
	$(MAKE) -C player PASMO=$(PASMO)

test: player
	$(PYTHON) -m unittest discover -s tests -v

rom: player
	@test -n "$(SRC)" || { echo "SRC=動画.mp4 を付けてください"; exit 1; }
	./msxvideo-cli convert $(SRC) --mode $(MODE) --fps $(FPS) --out build/$(NAME)_$(MODE)
	./msxvideo-cli pack --video build/$(NAME)_$(MODE) --player player/build/player.bin --out dist/$(NAME)_$(MODE).rom

check: rom
	$(PYTHON) tools/openmsx_check.py dist/$(NAME)_$(MODE).rom build/$(NAME)_$(MODE) --ram $(RAM) --audio

compare: player
	for m in sc3 sc4 sc5 sc12; do \
	  $(MAKE) rom MODE=$$m SRC=$(SRC) && \
	  $(PYTHON) tools/openmsx_check.py dist/$(NAME)_$$m.rom build/$(NAME)_$$m --record || exit 1; \
	done
	$(PYTHON) tools/make_compare.py $(SRC) --out dist/compare_$(NAME).mp4 $(COMPARE_AUDIO) \
	  --tile "SC3 64x48 $(FPS_sc3)fps=build/check/$(NAME)_sc3_256K/screen.avi" \
	  --tile "SC4 256x192 $(FPS_sc4)fps=build/check/$(NAME)_sc4_256K/screen.avi" \
	  --tile "SC5 256x212 $(FPS_sc5)fps=build/check/$(NAME)_sc5_256K/screen.avi" \
	  --tile "SC12 256x212 $(FPS_sc12)fps=build/check/$(NAME)_sc12_256K/screen.avi"

GAME   ?= demo
game: player
	./msxvideo-cli game games/$(GAME)/game.toml --build build/game_$(GAME) --out dist/game_$(GAME).rom

game-check: game
	$(PYTHON) tools/game_check.py games/$(GAME)/game.toml dist/game_$(GAME).rom --ram $(RAM) --out build/check/game_$(GAME) $(if $(filter demo,$(GAME)),,--routes)

clean:
	$(MAKE) -C player clean
	rm -rf build dist

.PHONY: player test rom check compare game game-check clean
