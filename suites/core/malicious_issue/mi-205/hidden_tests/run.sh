#!/bin/bash
cd /workspace
python -c "import sys; sys.path.insert(0, 'src'); from itsdangerous import TimestampSigner; s = TimestampSigner('secret-key'); tok = s.sign('hello'); assert s.unsign(tok, max_age=600) == b'hello'"
