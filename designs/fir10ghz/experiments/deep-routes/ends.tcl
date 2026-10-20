# Every endpoint's worst setup slack on a finished layout, and the worst
# register-to-register path in full — run by run.sh through ORFS's
# `make ... RUN_SCRIPT=ends.tcl run` with the point's own variables, so the
# libraries, RC and SDC are the ones the point was routed with.
source $::env(SCRIPTS_DIR)/util.tcl
source $::env(SCRIPTS_DIR)/read_liberty.tcl
read_db $::env(RESULTS_DIR)/6_final.odb
read_sdc $::env(RESULTS_DIR)/6_final.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_propagated_clock [all_clocks]
read_spef $::env(RESULTS_DIR)/6_final.spef
puts "=== ENDS ALL"
report_checks -path_delay max -format end -group_path_count 100000 -endpoint_path_count 1 -corner tc
puts "=== ENDS REG2REG"
report_checks -path_delay max -format end -group_path_count 100000 -endpoint_path_count 1 -corner tc \
    -from [all_registers -clock_pins] -to [all_registers -data_pins]
puts "=== PATH REG2REG"
report_checks -path_delay max -corner tc -from [all_registers -clock_pins] -to [all_registers -data_pins] \
    -fields {slew cap fanout} -digits 2
# and the worst reg -> reg path into each stage, so a class's margin comes with its cells
foreach {label pats} {
    pair {s0* s1* s2* s3* s4* s5* k0* k1* k2* k3* k4* k5*}
    p1 p1c* p2 p2c* p3 p3c* p4 p4c* pa1 pa*s1_* pa2 pa*s2_* pa3 pa*s3_*
    oa1 oa1_* oa2 oa2_* oa3 oa3_* oa4 oa4_* yq yq_*
} {
    set cells {}
    foreach pat $pats { set cells [concat $cells [get_cells -quiet $pat]] }
    if {[llength $cells] == 0} { continue }
    puts "=== CLASS PATH $label"
    catch { report_checks -path_delay max -corner tc -from [all_registers -clock_pins] \
        -to [get_pins -quiet -of_objects $cells -filter "direction == input"] -fields {fanout} -digits 2 }
}
puts "=== END"
