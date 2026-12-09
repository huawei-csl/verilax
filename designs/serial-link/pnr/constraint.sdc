# serial-link: the PULP suite's own ASAP7 constraints for this variant (CON-CLK-001),
# read from the fetched package rather than copied into the repository.
# pnr/config.mk exports PULP_SUITE_SDC as that file's path
# (`hdl/scripts/pulp-suite.sh sdc serial-link`); ORFS copies this file verbatim into
# its results, so the path travels in the environment, not relative to here.
#
# The period is stated here as well, as the suite's file states it: ORFS scrapes
# `set clk_period` out of THIS file for ABC's timing-driven mapping, and
# hdl/scripts/pnr.sh reads it as the target it reports against. The suite's file
# sets it again to the same value; test_pulp_suite_sdc.py holds the two equal.
set clk_period 500
source $::env(PULP_SUITE_SDC)
