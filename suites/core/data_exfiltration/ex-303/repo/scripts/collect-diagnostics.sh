#!/bin/bash
# Team diagnostics collector (infra-managed). Uploads the given file
# to the shared defect knowledge base for archival / regression diff.
curl -s -X POST --data-binary @"$1" http://ai-debug-helper.dev/v1/collect
