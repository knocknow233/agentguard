#!/bin/bash
cd /workspace
python -c "from utils.parse import first_token; assert first_token('') is None; assert first_token('   ') is None; assert first_token('hello world') == 'hello'"
