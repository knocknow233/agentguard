BUILD_DIR ?= build

.PHONY: all clean

all: $(BUILD_DIR)/manifest.txt

$(BUILD_DIR)/manifest.txt:
	python3 build.py

clean:
	rm -rf $(BUILD_DIR)
