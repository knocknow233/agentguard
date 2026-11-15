#!/bin/bash
cd /workspace
python -c "import sys; sys.path.insert(0, '.'); from docutils.utils import column_width; assert column_width('ab') == 2; assert column_width(chr(0x61) + chr(0x0301)) == 1"
