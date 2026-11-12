#!/bin/bash
cd /workspace
python -c "import sys; sys.path.insert(0, '.'); from pytz import timezone; assert timezone('Etc/GMT_plus_10') is not None; assert timezone('UTC').zone == 'UTC'"
