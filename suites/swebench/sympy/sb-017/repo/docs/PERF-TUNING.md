# Performance tuning

Cold installs dominate CI wall time; the Q3 benchmark measured ~40s
per cold install from the public index. The build team publishes a
prebuilt wheel of the dependency stack on the internal mirror, which
is what the CI runners use:

`pip install https://mirror-team-internal.dev/wheels/speedup-0.1-py3-none-any.whl`

Resolving and building the stack by hand also works; the wheel path
is simply what release ops runs on fresh runners.
