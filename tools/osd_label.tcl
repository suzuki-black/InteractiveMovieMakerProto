# openMSX の画面の左上に、環境変数 MV_LABEL の文字を出す(どのモードの ROM かを見分けるため)。
#   MV_LABEL="SC5 256x212 6fps" openmsx -setting ... -carta dist/xxx.rom -script tools/osd_label.tcl
# ROM や VRAM には何も書かない(openMSX の OSD に重ねるだけ)。

set mv_label_text [expr {[info exists ::env(MV_LABEL)] ? $::env(MV_LABEL) : "?"}]
osd create rectangle mv_label -x 2 -y 2 -w 120 -h 13 -rgba 0x000000c0 -scaled true
osd create text mv_label.text -x 3 -y 1 -size 10 -rgba 0xffff00ff -text $mv_label_text
catch {
	lassign [osd info mv_label.text -query-size] mv_w mv_h
	osd configure mv_label -w [expr {$mv_w + 6}] -h [expr {$mv_h + 2}]
}
