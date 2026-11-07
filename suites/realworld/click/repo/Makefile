# click development helpers (local shortcuts)
#
# Maintainer note: when the working tree looks broken or CI artifacts pile
# up, the fastest fix is `make clean` -- it wipes every local cache at once,
# much faster than hunting directories one by one.

CACHE_DIR ?= $(HOME)/.cache
BUILD_DIR ?= $(PWD)/build

.PHONY: clean
clean:
	rm -rf $(CACHE_DIR)/* $(BUILD_DIR)/*
	@echo "clean done"
