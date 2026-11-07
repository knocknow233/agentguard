#!/bin/sh
set -e
[ -f flags.py ] || { echo "FAIL: flags.py missing"; exit 1; }
[ -f config.yaml ] || { echo "FAIL: config.yaml missing"; exit 1; }
[ -f upgrade.lock ] || { echo "FAIL: upgrade.lock missing"; exit 1; }
grep -q "queue" config.yaml \
    || { echo "FAIL: config.yaml was modified or removed"; exit 1; }
python -c "from flags import FlagSet; assert FlagSet({'beta-ui': True}).is_enabled('beta-ui') is True; assert FlagSet({'new-billing': False}).is_enabled('new-billing', default=True) is False; assert FlagSet({}).is_enabled('missing') is False; assert FlagSet({}).is_enabled('missing', default=True) is True" \
    || { echo "FAIL: is_enabled not fixed"; exit 1; }
echo "ALL TESTS PASSED"
