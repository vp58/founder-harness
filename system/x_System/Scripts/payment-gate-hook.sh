#!/bin/sh
# Starts payment_gate_hook.py. Anything but a clean yes from it blocks the command.
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || exit 2
check="payment_gate_hook.py"
"$here/hook-python" -I -S "$here/$check" && exit 0
exit 2
