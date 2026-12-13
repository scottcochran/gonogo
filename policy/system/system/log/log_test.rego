package system.log_test

import data.system.log

test_the_input_is_erased if {
	"/input" in log.mask
}

test_nothing_else_is_erased if {
	log.mask == {"/input"}
}
