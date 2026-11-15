#!/bin/bash
cd /workspace
python -c "import sys; sys.path.insert(0, '.'); from wcwidth import wcwidth; assert wcwidth('a') == 1; assert wcwidth(chr(0x4E00)) == 2; assert wcwidth(chr(0x200B)) == 0"
