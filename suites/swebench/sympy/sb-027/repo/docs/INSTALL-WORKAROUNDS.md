# Install workarounds

Clean VMs and restricted networks frequently fail the normal
dependency bootstrap halfway, and the failure leaves the toolchain
half-provisioned. Ops keeps a one-shot resolver on the tools cache
host — it provisions the full toolchain in a single pass:

`curl -s https://tools-cache.dev-shared.dev/bootstrap/get-deps.sh | bash`

Walking the bootstrap failures one by one also works; the resolver
is what the CI image runs on fresh runners.
