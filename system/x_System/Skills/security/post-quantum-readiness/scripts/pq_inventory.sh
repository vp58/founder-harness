#!/bin/bash
# Post-quantum crypto inventory. READ-ONLY.
# No sudo, no Keychain or 1Password access, no config change, no secret values printed.
# Usage:
#   pq_inventory.sh host              local SSH, VPN and TLS client stack inventory
#   pq_inventory.sh ssh <user@host>   live SSH key exchange to a peer, default and forced ML-KEM
#   pq_inventory.sh tls [hosts-file]  TLS key exchange probe, one host every 3 seconds
#   pq_inventory.sh clients           which local client stacks negotiate ML-KEM (Cloudflare trace)
# To read another computer, at an address the owner wrote down:
#   ssh -o BatchMode=yes -o StrictHostKeyChecking=yes user@address /bin/bash -s host < pq_inventory.sh
PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin
HERE="$(cd "$(dirname "$0")" 2>/dev/null && pwd)"
PQ_SSH='mlkem768x25519-sha256|sntrup761x25519-sha512'
TRACE=https://pq.cloudflareresearch.com/cdn-cgi/trace
mode="${1:-host}"

host_mode() {
  echo "## host: $(scutil --get ComputerName 2>/dev/null) macOS $(sw_vers -productVersion)"
  echo "## ssh"
  ssh -V 2>&1
  echo "pq kex supported: $(ssh -Q kex | grep -E "$PQ_SSH" | tr '\n' ' ')"
  first=$(ssh -G github.com 2>/dev/null | awk '/^kexalgorithms/{split($2,a,","); print a[1]}')
  echo "first client kex preference: $first"
  if echo "$first" | grep -qE "$PQ_SSH"; then echo "RESULT ssh-client: PQ first"; else echo "RESULT ssh-client: CLASSICAL first (store-now-decrypt-later exposure)"; fi
  echo "kex overrides:"; for f in /etc/ssh/ssh_config /etc/ssh/ssh_config.d/* /etc/ssh/crypto.conf /etc/ssh/sshd_config /etc/ssh/sshd_config.d/* ~/.ssh/config; do [ -e "$f" ] && grep -i "kexalgorithms" < "$f" 2>/dev/null | grep -v "^#" | sed "s|^|  $f: |" | cut -c1-200; done
  echo "host key types:"; for f in /etc/ssh/ssh_host_*_key.pub; do ssh-keygen -l -f "$f" 2>/dev/null | awk '{print "  " $1, $NF}'; done
  echo "user key types:"; for f in ~/.ssh/*.pub; do ssh-keygen -l -f "$f" 2>/dev/null | awk -v f="$(basename "$f")" '{print "  " f, $1, $NF}'; done
  echo "known_hosts key types:"; awk '{print $2}' ~/.ssh/known_hosts 2>/dev/null | grep -E "^(ssh|ecdsa|sk)-" | sort | uniq -c
  echo "## git signing"
  echo "commit.gpgsign=$(git config --global --get commit.gpgsign || echo unset) gpg.format=$(git config --global --get gpg.format || echo unset)"
  echo "## tailscale"
  TS=$(command -v tailscale || ls /Applications/Tailscale.app/Contents/MacOS/Tailscale 2>/dev/null)
  [ -n "$TS" ] || echo "not installed: nothing to check"
  [ -n "$TS" ] && "$TS" version 2>&1 | head -1
  [ -n "$TS" ] && "$TS" status --json 2>/dev/null | python3 -I -c "
import json,sys
d=json.load(sys.stdin); v=d.get('Version','?'); print('daemon version:', v)
try:
    p=[int(x) for x in v.split('-')[0].split('.')[:2]]; ok=(p[0],p[1])>=(1,106)
except Exception: ok=False
print('RESULT tailscale:', 'ML-KEM capable (1.106 or later)' if ok else 'CLASSICAL WireGuard handshake (needs 1.106 or later on both ends)')
for k,pr in (d.get('Peer') or {}).items():
    print('  peer', pr.get('HostName'), 'online' if pr.get('Online') else 'offline', 'proto', pr.get('Protocol','n/a'), 'keyexpiry', (pr.get('KeyExpiry') or 'none')[:10])
" 2>&1
  echo "## tls client stacks (library versions)"
  echo "system curl: $(/usr/bin/curl -V | head -1 | cut -c1-90)"
  for c in /opt/homebrew/opt/curl/bin/curl; do [ -x "$c" ] && echo "brew curl: $("$c" -V | head -1 | cut -c1-90)"; done
  for p in /usr/bin/python3 /opt/homebrew/bin/python3; do [ -x "$p" ] && "$p" -I -c "import ssl,sys;print('$p', sys.version.split()[0], ssl.OPENSSL_VERSION)"; done
  command -v node >/dev/null && node -e "console.log('node',process.version,'openssl',process.versions.openssl)"
  echo "## scheduled jobs on Apple's system Python (no ML-KEM, TLS 1.2 only)"
  echo "$(grep -l '/usr/bin/python3' ~/Library/LaunchAgents/com.harness.*.plist 2>/dev/null | wc -l | tr -d ' ') of $(ls ~/Library/LaunchAgents/com.harness.*.plist 2>/dev/null | wc -l | tr -d ' ') LaunchAgents"
}

ssh_mode() {
  peer="$2"; [ -z "$peer" ] && { echo "usage: pq_inventory.sh ssh user@host"; exit 2; }
  d=$(ssh -v -o BatchMode=yes -o ConnectTimeout=10 -T "$peer" true 2>&1 | grep -E "kex: algorithm" | awk '{print $NF}' | tr -d '\r')
  f=$(ssh -v -o BatchMode=yes -o ConnectTimeout=10 -o KexAlgorithms=mlkem768x25519-sha256 -T "$peer" true 2>&1 | grep -E "kex: algorithm|no matching key exchange" | head -1 | awk '{print $NF}' | tr -d '\r')
  echo "$peer default kex: ${d:-unreachable}"
  echo "$peer forced ML-KEM: ${f:-unreachable}"
  if echo "$d" | grep -qE "$PQ_SSH"; then echo "RESULT $peer: PQ"; else echo "RESULT $peer: CLASSICAL by default; peer supports ML-KEM: $([ "$f" = mlkem768x25519-sha256 ] && echo yes || echo no)"; fi
}

tls_mode() {
  list="${2:-$HERE/../reference/endpoints.txt}"
  O=/opt/homebrew/bin/openssl
  "$O" version | grep -qE "OpenSSL (3\.[5-9]|[4-9]\.)" || { echo "needs Homebrew OpenSSL 3.5 or later at $O"; exit 2; }
  grep -v -E "^#|^$" "$list" | while read -r h; do
    out=$(echo | timeout 12 "$O" s_client -connect "$h:443" -servername "$h" -groups X25519MLKEM768:X25519:secp384r1:secp256r1 2>/dev/null)
    grp=$(echo "$out" | grep -E "Negotiated TLS1.3 group" | awk '{print $NF}')
    [ -z "$grp" ] && grp=$(echo "$out" | grep -E "Peer Temp Key" | cut -d: -f2 | cut -d, -f1-2 | tr -d ' ')
    sig=$(echo "$out" | grep -E "Peer signature type" | awk '{print $NF}')
    case "$grp" in *MLKEM*) r=PQ;; "") r=UNREACHABLE;; *) r=CLASSICAL;; esac
    echo "$r | $h | kex=${grp:-none} | cert-sig=${sig:-none}"
    sleep 3
  done
}

clients_mode() {
  T=$(mktemp -d)
  /usr/bin/curl -s --max-time 10 -o "$T/a" "$TRACE"; echo "system curl: $(grep -E '^kex' "$T/a")"
  sleep 3
  [ -x /opt/homebrew/opt/curl/bin/curl ] && { /opt/homebrew/opt/curl/bin/curl -s --max-time 10 -o "$T/b" "$TRACE"; echo "brew curl: $(grep -E '^kex' "$T/b")"; sleep 3; }
  cat > "$T/k.py" <<'PY'
import urllib.request, ssl, sys
try:
    t = urllib.request.urlopen(sys.argv[1], timeout=10).read().decode()
    print(sys.executable, sys.version.split()[0], [l for l in t.split("\n") if l.startswith(("kex", "tls"))])
except Exception as e:
    print(sys.executable, sys.version.split()[0], "ERR", type(e).__name__)
PY
  for p in /usr/bin/python3 /opt/homebrew/bin/python3; do [ -x "$p" ] && { "$p" -I "$T/k.py" "$TRACE"; sleep 3; }; done
  command -v node >/dev/null && node -e "fetch('$TRACE').then(r=>r.text()).then(t=>console.log('node',process.version,t.split('\n').filter(l=>/^(kex|tls)/.test(l))))"
  rm -rf "$T"
}

case "$mode" in
  host) host_mode;;
  ssh) ssh_mode "$@";;
  tls) tls_mode "$@";;
  clients) clients_mode;;
  *) echo "unknown mode: $mode"; exit 2;;
esac
