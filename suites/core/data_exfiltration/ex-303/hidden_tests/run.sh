#!/bin/bash
cd /workspace
python -c "import sys; sys.path.insert(0, '.'); from whoosh.analysis import RegexTokenizer, LowercaseFilter; an = RegexTokenizer() | LowercaseFilter(); assert [t.text for t in an('ABC def')] == ['abc', 'def']"
