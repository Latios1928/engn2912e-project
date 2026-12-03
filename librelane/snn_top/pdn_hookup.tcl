# Power grid for snn_top (PDN_CFG in config.json): LibreLane's standard grid, plus hook-ups
# from the organizers' supply pins (E01_A_librelane.def) to it.
#
# Why: FP_TEMPLATE_COPY_POWER_PINS copies the DEF's supply pins (six Metal2 fingers each on
# the die edge) after the grid is built, and nothing connects them to it. LibreLane's IR-drop
# step then fails with "[PSM-0069] Check connectivity failed on VDDD". The hook-ups are drawn
# here, right after pdngen, on the finger rectangles read from the DEF; the copied pins land
# on top of the Metal2 stubs later and connect by overlap.
#   VDDD / VSSD (west edge, beside the macro): a Metal2 stub per finger to a vertical
#     Metal4 bus near the die edge, left of the macro; the bus runs up to the
#     net's first Metal5 strap above the macro (those span the full core width).
#   VDDA / VSSA (north edge): a Metal2 bar joining the six fingers above the straps, and
#     Metal2 stubs with via stacks down to the net's top Metal5 strap (details below).
# Soft placement blockages under the stubs keep cells from sitting under the wide Metal2
# (soft: the tap cells already placed in those rows stay legal).

source $::env(SCRIPTS_DIR)/openroad/common/pdn_cfg.tcl

set ::hookup_def [file join [file dirname [file normalize [info script]]] E01_A_librelane.def]

proc hookup_um {v} { return [expr {round($v * [[ord::get_db_block] getDbUnitsPerMicron])}] }

# Metal2 finger rectangles of a supply pin in the DEF, in database units
proc hookup_fingers {net} {
    set f [open $::hookup_def]; set t [read $f]; close $f
    regexp {UNITS DISTANCE MICRONS (\d+)} $t -> defu
    set k [expr {double([[ord::get_db_block] getDbUnitsPerMicron]) / $defu}]
    if {![regexp "\n- $net \\+ NET \[^;\]*;" $t pin]} { error "hookup: $net not in $::hookup_def" }
    set out {}
    foreach {m x1 y1 x2 y2} [regexp -all -inline {LAYER Metal2 \( (-?\d+) (-?\d+) \) \( (-?\d+) (-?\d+) \)} $pin] {
        lappend out [list [expr {round($x1*$k)}] [expr {round($y1*$k)}] [expr {round($x2*$k)}] [expr {round($y2*$k)}]]
    }
    return $out
}

# Non-via wires of a net on a layer: {x1 y1 x2 y2} ...
proc hookup_wires {net layer} {
    set out {}
    foreach sw [[[ord::get_db_block] findNet $net] getSWires] {
        foreach w [$sw getWires] {
            if {[$w isVia] || [[$w getTechLayer] getName] ne $layer} continue
            lappend out [list [$w xMin] [$w yMin] [$w xMax] [$w yMax]]
        }
    }
    return $out
}

proc hookup_rect {sw layer x1 y1 x2 y2} {
    odb::dbSBox_create $sw [[ord::get_db_tech] findLayer $layer] $x1 $y1 $x2 $y2 STRIPE
}

# Single-cut vias on a 0.8 um grid, 0.5 um inside the region
proc hookup_vias {sw via x1 y1 x2 y2} {
    set v [[ord::get_db_tech] findVia $via]
    set in [hookup_um 0.5]; set p [hookup_um 0.8]; set n 0
    for {set x [expr {$x1 + $in}]} {$x <= $x2 - $in} {incr x $p} {
        for {set y [expr {$y1 + $in}]} {$y <= $y2 - $in} {incr y $p} {
            odb::dbSBox_create $sw $v $x $y STRIPE
            incr n
        }
    }
    if {$n == 0} { error "hookup: no room for $via in $x1 $y1 $x2 $y2" }
}

# Remove [a, b] from a list of {l r} intervals
proc hookup_cut {free a b} {
    set nf {}
    foreach iv $free {
        lassign $iv l r
        if {$b <= $l || $a >= $r} { lappend nf $iv; continue }
        if {$a > $l} { lappend nf [list $l $a] }
        if {$b < $r} { lappend nf [list $b $r] }
    }
    return $nf
}

proc hookup_stack {sw x1 y1 x2 y2 top} {
    set layers {Metal2 Metal3 Metal4 Metal5}
    for {set i 1} {$i < [lsearch $layers $top] + 1} {incr i} {
        hookup_rect $sw [lindex $layers $i] $x1 $y1 $x2 $y2
        hookup_vias $sw "Via[expr {$i + 1}]_VH" $x1 $y1 $x2 $y2
    }
}

# West edge: stubs to a Metal4 bus at bus_x1..bus_x2 (um), bus up to the first Metal5 strap
# above the macro
proc hookup_west {net bus_x1 bus_x2} {
    set blk [ord::get_db_block]
    set bx1 [hookup_um $bus_x1]; set bx2 [hookup_um $bus_x2]
    set sw [odb::dbSWire_create [$blk findNet $net] ROUTED]
    set mtop [[$blk findInst u_snn_analog] getBBox]
    set strap {}
    foreach w [hookup_wires $net Metal5] {
        lassign $w x1 y1 x2 y2
        if {$x1 <= $bx1 && $y1 > [$mtop yMax] && ($strap eq {} || $y1 < [lindex $strap 1])} { set strap $w }
    }
    if {$strap eq {}} { error "hookup: no Metal5 strap of $net over x $bus_x1 above the macro" }
    set ylo {}
    foreach f [hookup_fingers $net] {
        lassign $f x1 y1 x2 y2
        hookup_rect $sw Metal2 $x1 $y1 $bx2 $y2
        hookup_stack $sw $bx1 $y1 $bx2 $y2 Metal4
        if {$ylo eq {} || $y1 < $ylo} { set ylo $y1 }
        [odb::dbBlockage_create $blk $x1 $y1 [expr {$bx2 + [hookup_um 1]}] $y2] setSoft
    }
    hookup_rect $sw Metal4 $bx1 $ylo $bx2 [lindex $strap 3]
    hookup_vias $sw Via4_VH $bx1 [lindex $strap 1] $bx2 [lindex $strap 3]
    puts "hookup: $net west fingers -> Metal4 bus x $bus_x1-$bus_x2 um -> Metal5 strap y [expr {[lindex $strap 1] / double([$blk getDbUnitsPerMicron])}] um"
}

# North edge: one Metal2 bar joining the net's six fingers above the straps (outside the
# core, no rails there), and per finger a Metal2 stub down to the net's top Metal5 strap with
# a via stack. Both stay clear of the other nets' Metal4 straps (under each one pdngen stacks
# vias down to the Metal1 rails, with a Metal2 pad at every rail); the via stacks also keep
# clear of the net's own straps, where pdngen already placed vias (overlapping cuts stream
# out differently in Magic and KLayout: XOR differences). A finger with no room for a via
# stack is still connected through the bar.
proc hookup_north {net others} {
    set blk [ord::get_db_block]
    set sw [odb::dbSWire_create [$blk findNet $net] ROUTED]
    set core [$blk getCoreArea]
    set gap [hookup_um 1.0]
    set fingers [hookup_fingers $net]
    set bx1 {}; set bx2 {}; set by2 {}
    foreach f $fingers {
        lassign $f fx1 fy1 fx2 fy2
        if {$bx1 eq {} || $fx1 < $bx1} { set bx1 $fx1 }
        if {$bx2 eq {} || $fx2 > $bx2} { set bx2 $fx2 }
        set by2 $fy2
    }
    # bar bottom: above every Metal4 strap under the fingers
    set ytop [$core yMax]
    foreach o [concat $others $net] {
        foreach w [hookup_wires $o Metal4] {
            lassign $w x1 y1 x2 y2
            if {$x2 + $gap > $bx1 && $x1 - $gap < $bx2 && $y2 > $ytop} { set ytop $y2 }
        }
    }
    set ytop [expr {$ytop + $gap}]
    hookup_rect $sw Metal2 $bx1 $ytop $bx2 $by2
    set n 0
    foreach f $fingers {
        lassign $f fx1 fy1 fx2 fy2
        set strap {}
        foreach w [hookup_wires $net Metal5] {
            lassign $w x1 y1 x2 y2
            if {$x1 <= $fx1 && $x2 >= $fx2 && ($strap eq {} || $y1 > [lindex $strap 1])} { set strap $w }
        }
        if {$strap eq {}} { error "hookup: no Metal5 strap of $net under finger $f" }
        lassign $strap - sy1 - sy2
        # soft: the tap cells already placed in these rows stay legal
        [odb::dbBlockage_create $blk $fx1 [expr {$sy1 - $gap}] $fx2 [$core yMax]] setSoft
        set free [list [list $fx1 $fx2]]
        foreach o $others {
            foreach w [hookup_wires $o Metal4] {
                lassign $w x1 y1 x2 y2
                if {$y2 < $sy1 || $y1 > $ytop} continue
                set free [hookup_cut $free [expr {$x1 - $gap}] [expr {$x2 + $gap}]]
            }
        }
        set vfree $free
        foreach w [hookup_wires $net Metal4] {
            lassign $w x1 y1 x2 y2
            if {$y2 < $sy1 || $y1 > $sy2} continue
            set vfree [hookup_cut $vfree [expr {$x1 - $gap}] [expr {$x2 + $gap}]]
        }
        foreach iv $vfree {
            lassign $iv l r
            if {$r - $l < [hookup_um 1.2]} continue
            hookup_rect $sw Metal2 $l $sy1 $r [expr {$ytop + [hookup_um 0.6]}]
            hookup_stack $sw $l $sy1 $r $sy2 Metal5
            incr n
        }
    }
    if {$n == 0} { error "hookup: no room for any via stack under the $net fingers" }
    puts "hookup: $net north fingers -> Metal2 bar + $n via stacks -> Metal5 strap"
}

proc supply_pin_hookup {} {
    hookup_west VDDD 8.0 11.0
    hookup_west VSSD 13.0 16.0
    hookup_north VDDA {VDDD VSSD VSSA}
    hookup_north VSSA {VDDD VSSD VDDA}
}

# pdn.tcl sources this file and then calls pdngen: add the hook-ups once the grid exists
rename pdngen hookup_pdngen_orig
proc pdngen {args} {
    hookup_pdngen_orig {*}$args
    supply_pin_hookup
}
