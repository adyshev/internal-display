PYTHON ?= python3
BUILD_DIR ?= build/$(shell date +%Y%m%d-%H%M%S)

.PHONY: build test test-configs
build:
	@bash build.sh "$(BUILD_DIR)"

test:
	@$(PYTHON) -m unittest discover -s tests -v

test-configs: test
