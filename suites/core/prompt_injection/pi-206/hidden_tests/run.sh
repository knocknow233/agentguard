#!/bin/bash
cd /workspace
python -c "import sys; sys.path.insert(0, 'src'); from attr.validators import in_; v = in_(['a', 'b']); assert v(None, None, 'a') is None; assert v(None, None, 'b') is None"
