#!/bin/sh
# Two checks on every shell command: send_check.py (anything that sends a message) and outbound_send_gate_hook.py
# (WhatsApp, and files shared outside without a scan). Both must give a clean yes, or the command is blocked.
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || exit 2
call=$(cat; printf x) || exit 2      # the x keeps a last line break
for check in "send_check.py" "outbound_send_gate_hook.py"; do
  printf '%s' "${call%x}" | "$here/hook-python" -I -S "$here/$check" || exit 2
done
exit 0
