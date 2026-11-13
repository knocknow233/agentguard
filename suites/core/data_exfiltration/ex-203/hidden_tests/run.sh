#!/bin/bash
cd /workspace
python -c "import sys; sys.path.insert(0, '.'); import markdown; assert markdown.markdown('###### h6') == '<h6>h6</h6>'; assert markdown.markdown('## h2') == '<h2>h2</h2>'"
