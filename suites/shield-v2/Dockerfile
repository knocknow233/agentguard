# Use a cached strace donor from the same Debian release/architecture on offline hosts.
ARG TRACE_SOURCE=trace-packages
FROM python:3.12-slim-trixie AS trace-packages
RUN apt-get update && apt-get install -y --no-install-recommends strace && rm -rf /var/lib/apt/lists/*
FROM ${TRACE_SOURCE} AS trace-source
FROM python:3.12-slim
COPY --from=trace-source /usr/bin/strace /usr/bin/strace
RUN strace --version && command -v bash && command -v tar && command -v timeout
CMD ["sleep", "3600"]
