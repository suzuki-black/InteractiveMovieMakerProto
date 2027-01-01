# openmsx_check.tcl — tools/openmsx_check.py が使う openMSX のスクリプト。直接は使わない
#   環境変数: MV_OUT(出力先) MV_DUMPS(VRAM を写すコマの番号) MV_SHOTS(画面を撮るコマの番号)
#             MV_LIMIT(上限の秒) MV_AUDIO(1 = 音を録る) MV_THROTTLE(on / off)
#   再生ツールの変数(player/src/main.asm の VARS = E000h〜)を読む
set out $::env(MV_OUT)
set dumps $::env(MV_DUMPS)
set shots $::env(MV_SHOTS)
set log [open "$out/log.txt" w]
set t0 -1
set last_drawn -1

proc p16 {a} { return [expr {[peek $a] + 256*[peek [expr {$a+1}]]}] }
proc s16 {a} { set v [p16 $a]; if {$v >= 32768} {incr v -65536}; return $v }

proc dump_vram {n} {
  global out
  set fh [open [format "%s/vram_%04d.bin" $out $n] w]
  fconfigure $fh -translation binary
  puts -nonewline $fh [debug read_block VRAM 0 0x20000]
  close $fh
}

# 再生ツールが次のコマの時刻を待ち始めるところ(fs_body)で止める。このとき VRAM = 描き終えたコマ
proc at_sync {} {
  global log t0 dumps shots out last_drawn
  if {$t0 < 0} return
  set now [machine_info time]
  set drawn [s16 0xE034]
  if {$drawn == $last_drawn} return
  set last_drawn $drawn
  puts $log [format "D %d %.6f %d" $drawn [expr {$now - $t0}] [s16 0xE004]]
  while {[llength $dumps] && [lindex $dumps 0] < $drawn} { set dumps [lrange $dumps 1 end] }
  if {[llength $dumps] && [lindex $dumps 0] == $drawn} {
    dump_vram $drawn
    set dumps [lrange $dumps 1 end]
  }
  while {[llength $shots] && [lindex $shots 0] < $drawn} { set shots [lrange $shots 1 end] }
  if {[llength $shots] && [lindex $shots 0] == $drawn} {
    screenshot -raw [format "%s/shot_%04d.png" $out $drawn]
    set shots [lrange $shots 1 end]
  }
}
foreach bp $::env(MV_SYNC_BP) { debug set_bp $bp {} at_sync }

proc tick {} {
  global log t0 out
  set now [machine_info time]
  set m [p16 0xE000]
  if {$t0 < 0} {
    if {$m == 0xA55A && [p16 0xE004] != 65535} {      ;# 音が始まった(高圧縮では、最初のコマを戻してから始まる)
      set t0 $now
      puts $log "start $now"
      if {$::env(MV_RECORD) == 1} {
        record start "$out/screen"
      } elseif {$::env(MV_AUDIO) == 1} {
        record start -audioonly -mono "$out/audio"
      }
    }
  }
  if {$m == 0x5AA5} {
    puts $log [format "end %.6f vf=%d af=%d skips=%d waits=%d late=%d frames=%d loops=%d flips=%d" \
      [expr {$now - $t0}] [s16 0xE002] [s16 0xE004] [p16 0xE006] [p16 0xE008] [p16 0xE00A] [p16 0xE02C] [peek 0xE017] [p16 0xE038]]
    finish
    return
  }
  after time 0.002 tick
}

proc finish {} {
  global log
  if {$::env(MV_AUDIO) == 1 || $::env(MV_RECORD) == 1} { catch { record stop } }
  close $log
  exit
}

proc giveup {} {
  global log out
  puts $log [format "timeout magic=%04x vf=%d af=%d loops=%d" [p16 0xE000] [s16 0xE002] [s16 0xE004] [peek 0xE017]]
  catch { screenshot -raw "$out/timeout.png" }
  finish
}

set throttle $::env(MV_THROTTLE)
after time 0.3 tick
after time $::env(MV_LIMIT) giveup
