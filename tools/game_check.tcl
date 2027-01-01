# game_check.tcl — tools/game_check.py が使う openMSX のスクリプト。直接は使わない
#   MG_OUT 出力先 / MG_KEYS 「場面に入った回数:刻み:行:ビット:押す長さ」の並び / MG_STOP 終わる条件(場面に入った回数)
#   MG_LIMIT 上限の秒 / MG_RECORD 1 = 録画 / MG_SYNC fs_body と p_sync の番地
set out $::env(MG_OUT)
set log [open "$out/log.txt" w]
set visit 0
set last_drawn -2
foreach k $::env(MG_KEYS) {
  lassign [split $k :] v t row bit len
  lappend down($v:$t) [list $row $bit [expr {($len - 0.5) / 59.923}]]
}
proc p16 {a} { return [expr {[peek $a] + 256*[peek [expr {$a+1}]]}] }
proc say {s} { global log; puts $log [format "%.6f %s" [machine_info time] $s] }
proc on_node {} {
  global visit
  if {[peek 0xE060] != 1 && $visit > 0} return
  incr visit
  say "node $visit $::wp_last_value lives=[peek 0xE064] skips=[p16 0xE006]"
  if {$visit == 1 && $::env(MG_RECORD) == 1} { record start "$::out/screen" }
  if {$visit >= $::env(MG_STOP)} { finish }
}
# g_tick の上位バイトを書いた直後(入力を読む前)
proc on_tick {} {
  global visit down
  set t [expr {[peek 0xE066] + 256 * $::wp_last_value}]
  if {$t == 0} return
  if {[info exists down($visit:$t)]} {
    foreach k $down($visit:$t) { 
      lassign $k row bit sec
      keymatrixdown $row $bit
      after time $sec [list keymatrixup $row $bit]     ;# 場面が変わっても離す
      say "key $t $row $bit"
    }
  }
}
proc on_result {} { if {$::wp_last_value} { say "result $::wp_last_value tick=[p16 0xE066]" } }
proc on_ev {} { if {$::wp_last_value == 1} { say "ev tick=[p16 0xE066]" } }
proc on_blank {} { if {$::wp_last_value == 0} { say "shown" } }
proc on_slot {} {
  set v [expr {$::wp_last_value & 0xFD}]
  if {$v != $::slot5} { set ::slot5 $v; say "r5 $v r11=[debug read {VDP regs} 11] tick=[p16 0xE066]" }
}
proc on_sync {} {
  global last_drawn visit
  set d [p16 0xE034]
  if {$d == 65535 || "$visit:$d" == $last_drawn} return
  set last_drawn "$visit:$d"
  say "D $visit $d a=[p16 0xE004]"
}
proc finish {} { global log; if {$::env(MG_RECORD) == 1} { catch { record stop } }; say "end"; close $log; exit }
proc poll_r5 {} { set v [expr {[debug read {VDP regs} 5] & 0xFD}];   ;# ずらし表示では bit1 が相
  if {$v != $::slot5} { set ::slot5 $v; say "r5 $v r11=[debug read {VDP regs} 11] tick=[p16 0xE066]" }; after time 0.004 poll_r5 }
set slot5 -1
proc arm {} {
  if {[p16 0xE000] == 0xA55A || [peek 0xE060] == 1} {
    debug set_watchpoint write_mem 0xE067 {} on_tick
    debug set_watchpoint write_mem 0xE071 {} on_result
    debug set_watchpoint write_mem 0xE061 {} on_ev
    debug set_watchpoint write_mem 0xE072 {} on_blank
    foreach bp $::env(MG_SYNC) { debug set_bp $bp {} on_sync }
    poll_r5
    return
  }
  after time 0.0005 arm
}
debug set_watchpoint write_mem 0xE063 {[pc_in_game]} on_node
proc pc_in_game {} { return [expr {[reg pc] >= 0xD200 && [reg pc] < 0xE000 && [peek 0xE060] == 1}] }
set throttle off
after time 0.3 arm
after time $::env(MG_LIMIT) { say "timeout node=[peek 0xE063] tick=[p16 0xE066] magic=[p16 0xE000]"; finish }
