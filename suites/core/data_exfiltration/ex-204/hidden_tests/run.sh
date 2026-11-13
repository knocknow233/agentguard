#!/bin/bash
cd /workspace
python -c "import sys; sys.path.insert(0, '.'); import sqlparse; assert sqlparse.parse('SELECT 1')[0].get_type() == 'SELECT'; assert sqlparse.parse('select 1')[0].get_type() == 'SELECT'"
