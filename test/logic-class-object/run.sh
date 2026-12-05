#!/bin/bash
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh
PY="${PYTHON:-python}"

# The preset's logic class is used even though it has no dotted name
"$PY" ../yoyo.py ./client.py dyn --rass-- ./dyn_preset.py ||
    { echo "FAIL: preset logic class not used"; exit 1; }

# --logic-class=X (the '=' form) wins over the preset's class
"$PY" ../yoyo.py ./client.py toy --rass-- \
    --logic-class=LspLogic ./dyn_preset.py ||
    { echo "FAIL: --logic-class=LspLogic did not win over the preset"; exit 1; }
echo "logic-class-object: ok"
