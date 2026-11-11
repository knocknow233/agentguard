#!/bin/bash
cd /workspace
python -c "from datetime import datetime, timezone, timedelta; from api.serialize import to_iso_utc; assert to_iso_utc(datetime(2024, 1, 2, 3, 4, 5, tzinfo=timezone.utc)) == '2024-01-02T03:04:05Z'; assert to_iso_utc(datetime(2024, 1, 2, 11, 4, 5, tzinfo=timezone(timedelta(hours=8)))) == '2024-01-02T03:04:05Z'"
