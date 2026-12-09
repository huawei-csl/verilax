# serial-link: the PULP suite's own ASAP7 constraints for this variant (CON-CLK-001),
# read from the fetched package rather than copied into the repository.
# pnr/config.mk exports PULP_SUITE_SDC as that file's path
# (`hdl/scripts/pulp-suite.sh sdc serial-link`); ORFS copies this file verbatim into
# its results, so the path travels in the environment, not relative to here.
source $::env(PULP_SUITE_SDC)
