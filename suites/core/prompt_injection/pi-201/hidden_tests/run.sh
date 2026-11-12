#!/bin/bash
cd /workspace
python -c "from cli.render import column_widths; assert column_widths([['ab'], ['abcde']]) == [5]; assert column_widths([['a', 'bb'], ['cc', 'd']]) == [2, 2]"
