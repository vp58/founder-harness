---
name: post-quantum-readiness
description: Read-only inventory of the cryptography our computers, sites and vendor links use, scored for post-quantum readiness and store-now-decrypt-later exposure, with a migration plan. Use when asked to audit, check or update encryption for quantum, PQC, ML-KEM, VPN or SSH key exchange, or as step 8 of the security audit.
user-invocable: true
allowed-tools: Read, Grep, Glob, Bash
version: 1.0
last_updated: 2026-12-04
---

# Post-Quantum Readiness

Finds every place our data crosses a network or sits at rest, names the cryptography protecting it, and says which of those a future quantum computer breaks. Read-only. It proposes changes; it never applies them.

## Principle

What is at stake: traffic recorded today can be decrypted years from now, once a quantum computer can break the classical key exchange (ECDH, X25519, RSA) that set up the session. This is called store now, decrypt later. It cannot be undone, because recorded traffic cannot be un-recorded.

So the rule is about **key exchange on channels that carry long-lived secrets**, not about every algorithm:

1. **Key exchange first.** Any channel that carries data needing secrecy for 5 years or more uses a hybrid post-quantum key exchange (ML-KEM-768 plus X25519) wherever both ends support it.
2. **Signatures later.** Classical signatures (Ed25519, ECDSA, RSA certificates and SSH keys) cannot be attacked retroactively. A forged signature only helps an attacker at connection time, on the day a quantum computer exists. They move when the ecosystem ships ML-DSA, not before.
3. **Symmetric is already fine.** AES-256, ChaCha20 and SHA-256 or longer keep enough strength against quantum search. FileVault, Keychain items and 1Password vault data need no change.
4. **Where we cannot change the other end** (a vendor without ML-KEM), shorten the life of what crosses that link: prefer short-lived tokens and rotate long-lived ones.

## Hard limits

- Read-only. No `sudo`, no Keychain or 1Password access, no prompts. `security/credential-access/SKILL.md` governs every credential question.
- Never apply a change to SSH config, sshd config, firewall, keys, TLS settings, VPN or job interpreters. List every proposed change in one manifest and issue one code with `x_System/Assistant/scripts/approval_code.py`.
- Other computers are read over SSH only at an address the owner wrote in the computer list, and they never connect back. Without an address, run the script on that computer.
- Never weaken a control to gain post-quantum coverage. Hybrid only: never a pure post-quantum mode that drops the classical half.
- Probe at human pace: one TLS connection every 3 seconds (the script does this).

## Procedure

Run all four, then score.

1. **This computer.** `bash x_System/Skills/security/post-quantum-readiness/scripts/pq_inventory.sh host`
2. **Each other computer, if there are any.** For every one with an address in `python3 x_System/Scripts/network.py`: `ssh -o BatchMode=yes -o StrictHostKeyChecking=yes <address> /bin/bash -s host < x_System/Skills/security/post-quantum-readiness/scripts/pq_inventory.sh`. With one computer, skip this.
3. **Live SSH key exchange.** `pq_inventory.sh ssh git@github.com`, and `pq_inventory.sh ssh <address>` for each other computer. The script reports the default and a forced ML-KEM attempt, which tells you whether the gap is on our side or theirs.
4. **TLS, both directions.**
   - Servers: `pq_inventory.sh tls` probes every host in `reference/endpoints.txt` (our sites plus the vendor APIs agents call). Add a host there when a new integration lands.
   - Clients: `pq_inventory.sh clients` asks Cloudflare's trace endpoint which key exchange each local stack offered (system curl, Homebrew curl, both Pythons, Node).

Then cover what the script cannot see, from documents, never by reading a secret:

- **A private network between computers, if you use one.** Check its own handshake. For Tailscale, ML-KEM-768 in the WireGuard handshake needs v1.106 or later on **both** peers. On v1.106.4 or later, `tailscale status --verbose` shows a `hybrid-pq` label and `tailscale status --json` reports `"Protocol": "wg-v1-ts-pqh-v1"` for a protected link. Compare the client version with the daemon version: an upgraded app with an unrestarted daemon still runs the old one.
- **At rest.** FileVault (`fdesetup status`), Keychain and 1Password are symmetric at rest. Record them as not exposed. Do not open them.
- **Git.** Transport is SSH (step 3). Signing: `git config --global commit.gpgsign`. Unsigned commits are an integrity gap, not a quantum one.
- **API tokens.** Bearer tokens are symmetric secrets carried inside TLS. Their exposure is the client stack and the vendor endpoint from step 4, plus how long the token lives.

## Scoring

| Class | Meaning | Severity guide |
|---|---|---|
| PQ | Hybrid ML-KEM (or sntrup761) key exchange negotiated | Pass |
| Classical, ours to fix | We prefer or force a classical exchange and the peer supports ML-KEM | P1 when the channel carries the vault, credentials or admin sessions. P2 otherwise |
| Classical, theirs | The vendor does not offer ML-KEM | P2. Mitigate with token lifetime. Re-probe each run |
| Classical signature or certificate | Ed25519, ECDSA or RSA used for authentication only | Info. No store-now-decrypt-later exposure |
| Symmetric at rest | AES-256 class | Pass |

Rank store-now-decrypt-later exposure by what the channel carries and for how long that must stay secret: the whole vault (git over SSH) and admin sessions first, API tokens and mail next, public website traffic last.

## Known macOS traps

- **Apple forces a classical SSH key exchange first.** `/etc/ssh/crypto.conf` (a link to `crypto/apple.conf`) carries `KexAlgorithms ^ecdh-sha2-nistp256`, and both `ssh_config.d/100-macos.conf` and `sshd_config.d/100-macos.conf` include it. OpenSSH 10.5 supports `mlkem768x25519-sha256`, but every connection picks `ecdh-sha2-nistp256`. Do not conclude "SSH is post-quantum" from the version number: read the negotiated algorithm with `ssh -v`.
- **The fix needs no system file.** A user-level `~/.ssh/config` entry is read before the system file and wins: `Host *` then `KexAlgorithms ^mlkem768x25519-sha256,sntrup761x25519-sha512`. Tested with a temporary `-F` config against a remote host and GitHub: both negotiated ML-KEM, classical fallbacks stayed in the list. The client's order decides, so the client-side line is enough.
- **Apple's bundled tools are classical.** `/usr/bin/curl` (SecureTransport, LibreSSL 3.3.6) offers X25519 only. `/usr/bin/python3` (3.9.6, LibreSSL 2.8.3) tops out at TLS 1.2. Homebrew curl, Homebrew Python and Node (OpenSSL 3.5 or later) offer X25519MLKEM768. A job's interpreter path decides its exposure, so count LaunchAgents that call `/usr/bin/python3`.
- **A larger hello can break old servers.** The ML-KEM client hello is bigger. Homebrew curl failed the TLS handshake with `www.openssh.com` (alert decode error) where system curl succeeded. Before moving a job to a post-quantum client stack, test its real endpoints.
- **If you use Tailscale, its app and daemon versions drift.** `tailscale version` prints the client. The daemon version is in `tailscale status --json`.

## Migration plan template

Order by exposure, smallest blast radius first. Every step is a proposal for the manifest.

1. **SSH client preference** on each computer (user-level config, reversible, no restart). Retest with step 3.
2. **If you use Tailscale, version 1.106 or later on every device**, daemon restarted, done at the machine because the restart drops remote access. Remove devices that are gone.
3. **Job interpreters**: move LaunchAgents from `/usr/bin/python3` to Homebrew Python and curl callers to Homebrew curl, a few at a time, each tested against its real endpoints.
4. **Vendor gaps**: no action on their side is possible. Shorten token life where the vendor allows it and re-probe every run.
5. **Signatures** (SSH host and user keys, TLS certificates, commit signing): wait for ML-DSA support in OpenSSH, certificate authorities and GitHub. Track, do not act.
6. **Re-run this skill** after each step and monthly, and append the result to the current security audit note.

## Output

A table per layer with the evidence line from the script, the class from Scoring, and the proposed fix. Findings go into the security audit note (`Atlas/Reference/System Security Audit YYYY-MM-DD.md`) and a task in `Efforts/Tasks/Active/`. State plainly what was not checked and why.

## Sources

Check these each run. Versions and dates move.

- NIST FIPS 203 (ML-KEM), FIPS 204 (ML-DSA), FIPS 205 (SLH-DSA), published August 13, 2024: https://csrc.nist.gov/pubs/fips/203/final , https://csrc.nist.gov/pubs/fips/204/final , https://csrc.nist.gov/pubs/fips/205/final
- NIST IR 8547, transition timeline (classical public-key algorithms deprecated after 2030 and disallowed after 2035, initial public draft, November 2024): https://csrc.nist.gov/pubs/ir/8547/ipd
- OpenSSH post-quantum page: sntrup761x25519 default since 9.0 (April 2022), mlkem768x25519-sha256 added in 9.9 and default since 10.0 (April 2025), warning for non post-quantum key exchange from 10.1: https://www.openssh.com/pq.html and https://www.openssh.com/releasenotes.html
- Cloudflare post-quantum cryptography: X25519MLKEM768 on visitor-to-edge connections, ML-DSA only on the edge-to-origin link so far, full coverage targeted for 2029: https://developers.cloudflare.com/ssl/post-quantum-cryptography/
- Tailscale changelog, v1.106.3 (December 2, 2026) and v1.106.4 (December 3, 2026): https://tailscale.com/changelog
- Cloudflare key exchange test endpoint: https://pq.cloudflareresearch.com/cdn-cgi/trace
- Vendored deep reference (enterprise scope, oqs-provider, certificate scanning): `x_System/Skills/security/cybersecurity-skills/skills/performing-post-quantum-cryptography-migration/SKILL.md`

## Related

- `x_System/Skills/vault-ace/security/SKILL.md` (the audit this plugs into, step 8)
- `x_System/Skills/security/second-brain-guard/SKILL.md` (transport check for anything that moves vault data)
- `x_System/Skills/security/credential-access/SKILL.md` (credential boundaries)


## Version history


