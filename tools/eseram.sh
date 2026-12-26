#!/bin/bash
# ESERAMair(交換できない機材)へ ROM を送る。1 回の実行で通信は 1 回だけ。失敗しても送り直さない。
#   tools/eseram.sh backup            いまの中身 1MB を backup/ に保存する
#   tools/eseram.sh write  ROM        先頭から書き込む(30 分以内の控えが無いと止まる)
#   tools/eseram.sh verify ROM        読み戻して照合する
#   tools/eseram.sh restore 控え      控えを書き戻す
set -eu
cd "$(dirname "$0")/.."
URL=${ESERAM_URL:-http://eseram.local:8080}
DIR=${ESERAM_BACKUP:-backup}
FULL=1048576
CURL=(curl -fsS --http1.1 -H "Connection: close" -H "Expect:" --max-time 120)
size() { wc -c < "$1" | tr -d ' '; }
send() { "${CURL[@]}" -H "Content-Type: application/octet-stream" --data-binary "@$1" "$URL/ram?start=0x0"; echo; }
case "${1:-}" in
backup)
	mkdir -p "$DIR"
	f="$DIR/eseram-$(date +%Y%m%d-%H%M%S).bin"
	"${CURL[@]}" "$URL/ram?start=0&size=$FULL" -o "$f.part"
	[ "$(size "$f.part")" = "$FULL" ] || { echo "大きさが違う: $(size "$f.part")"; exit 1; }
	mv "$f.part" "$f"; echo "控え: $f"; shasum -a 256 "$f" ;;
write)
	[ "$(size "$2")" -le "$FULL" ] || { echo "1MB を超えている"; exit 1; }
	[ -n "$(find "$DIR" -name 'eseram-*.bin' -mmin -30 2>/dev/null)" ] || { echo "30 分以内の控えが無い。先に backup"; exit 1; }
	send "$2" ;;
verify)
	t=$(mktemp); trap 'rm -f "$t"' EXIT
	"${CURL[@]}" "$URL/ram?start=0&size=$(size "$2")" -o "$t"
	cmp "$2" "$t" && echo "一致($(size "$2") バイト)" ;;
restore)
	[ "$(size "$2")" = "$FULL" ] || { echo "1MB ちょうどの控えではない"; exit 1; }
	send "$2" ;;
*) sed -n 2,6p "$0"; exit 1 ;;
esac
