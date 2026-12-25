"""Phone approvals sealed on the iPhone.

Do not sign phone taps with a shared secret
stored on the computer. A program that can read the secret could forge a tap.

NOTHING on the computer may produce a phone approval.

  1. The tap is signed on the phone by a passkey (WebAuthn, ES256). The private
     key lives in the phone's secure hardware and requires user verification, such as Face ID on a supported iPhone. The computer
     holds public keys only.
  2. The phone signs a "statement" naming the exact draft:
         {"v":2,"kind":"send"|"cancel","sha12":..,"full_sha":..,
          "nonce":<32 hex>,"iat":..,"nbf":..,"exp":..}
     WebAuthn challenge = SHA-256(canonical statement). A send statement cannot
     fire before nbf (iat + the 30 second Undo window) or after exp.
  3. A public key is trusted only if Discord itself confirms Owner approved it.
     The local registry file is a cache and is never trusted: on every use this
     module re-reads one Discord message over the API. It must be authored by
     Owner's own Discord account, in the Feed thread, and its whole text must be
     the pairing line: "feed-pair" plus the first 96 bits of the SHA-256
     fingerprint of that exact public key. The phone computes the line from its
     own key and copies it; Owner pastes it. A bot token cannot post as Owner,
     and nobody can make a second key with the same 96 bits, so writing files
     on the computer, or posting as the bot, adds no key. Avoid short typed codes
     because a program on the computer could search for a rogue key or fake card id
     until 6 digits match. To unpair a phone for good, the owner deletes their
     pairing line in Discord.
  4. Every nonce works once (one O_EXCL file per nonce). Undo burns the nonce,
     so a copied approval is dead after Undo.

What this does NOT cover (same as the Discord Approve path): a program that
rewrites this verifier, the daemon or the served web app.

Used by marker-watcher.py (the decision) and by the feed bridge (early feedback
only). No secret is read or stored here. Needs `cryptography`; without it every
phone approval is refused.
"""
from __future__ import annotations

import base64
import contextlib
import fcntl
import hashlib
import hmac
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Callable, Optional

CONFIG = Path(os.path.expanduser("~/.config/feed-bridge"))
REGISTRY_FILE = CONFIG / "passkeys.json"
OFF_FILE = CONFIG / "phone-send-off"
STATE = Path(os.path.expanduser("~/.local/state/feed-bridge"))
NONCE_DIR = STATE / "nonces"
CARD_LOG = STATE / "pairing-cards.json"

# Pinned on purpose: the daemon never takes these from a file an agent can edit.
ORIGIN = "https://your-host.example:8443"
ANCHOR_CHANNEL_ID = "100000000000237621"   # the Feed app thread in #chat
APPROVER_USER_ID = "000000000000000000"     # Owner

UNDO_SEC = 30            # a send statement cannot fire sooner than this after iat
SEND_VALID_SEC = 180     # how long after nbf a send statement stays usable
CANCEL_VALID_SEC = 120
MAX_SKEW_SEC = 90        # phone clock vs computer clock, at the daemon
TAP_SKEW_SEC = 10        # at tap time the bridge refuses a phone clock further off than this,
                         # so a slow phone clock can never shrink the Undo window by more
MAX_LIFETIME_SEC = 600
PAIR_WINDOW_SEC = 900    # a pairing request waits 15 minutes for Owner's pairing line
PAIR_HEX = 24            # 96 bits of the key fingerprint go in the pairing line
PAIR_PREFIX = "feed-pair"
MAX_CARDS_PER_HOUR = 4
DISCORD_EPOCH_MS = 1420070400000

OK, WAIT, REFUSE = "ok", "wait", "refuse"

HEX12 = re.compile(r"^[0-9a-f]{12}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
NONCE_RE = re.compile(r"^[0-9a-f]{32}$")
B64U = re.compile(r"^[A-Za-z0-9_-]+$")
SNOWFLAKE = re.compile(r"^[0-9]{15,22}$")
STATEMENT_KEYS = ("v", "kind", "sha12", "full_sha", "nonce", "iat", "nbf", "exp")
P256_SPKI_PREFIX = bytes.fromhex("3059301306072a8648ce3d020106082a8648ce3d030107034200")
# iPhone app keys (for sending drafts from the native app). The App
# Store build has no WebAuthn (that needs an Apple associated domain on a public
# site). It makes an Ed25519 key on the phone and keeps the private half in the
# iOS keychain behind Face ID (expo-secure-store requireAuthentication, this
# device only), so every signature needs a Face ID match on that phone. Same
# statement, same pairing line in Discord, same one-use nonce and time window.
ED25519_SPKI_PREFIX = bytes.fromhex("302a300506032b6570032100")
NATIVE_TYPE = "native_ed25519"
NATIVE_FORMAT = "native-ed25519-v1"
NATIVE_SIGN_PREFIX = b"feed-native-send-v1\n"
NATIVE_ENROLL_PREFIX = b"feed-native-enroll-v1\n"


class Transient(Exception):
    """Discord could not be reached. Never treated as approval or as refusal."""


# ---- small helpers ----------------------------------------------------------

def b64u_decode(s: Any, max_len: int = 4096) -> bytes:
    if not isinstance(s, str) or not s or len(s) > max_len or not B64U.fullmatch(s):
        raise ValueError("bad base64url")
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def b64u_encode(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def origin_rp_id(origin: str) -> str:
    host = origin.split("://", 1)[-1].split("/", 1)[0]
    return host.rsplit(":", 1)[0] if ":" in host else host


def fingerprint(spki_der: bytes) -> str:
    return hashlib.sha256(spki_der).hexdigest()


def pair_text(fp_hex: str) -> str:
    """The pairing line. The phone computes the same text from its own key."""
    return f"{PAIR_PREFIX} {fp_hex[:PAIR_HEX]}"


def snowflake_ms(message_id: str) -> int:
    return (int(message_id) >> 22) + DISCORD_EPOCH_MS


def snowflake_at(ms: float) -> str:
    """The smallest message id Discord could assign at this time."""
    return str(max(0, int(ms) - DISCORD_EPOCH_MS) << 22)


def canonical_statement(st: dict) -> bytes:
    return json.dumps({k: st[k] for k in STATEMENT_KEYS}, sort_keys=True,
                      separators=(",", ":")).encode()


def _is_int(x: Any) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


# ---- the statement ----------------------------------------------------------

def statement_check(st: Any, kind: str, sha_stem: str, now: Optional[float] = None) -> tuple:
    """(status, reason). WAIT means genuine so far but before nbf: try again later."""
    now = time.time() if now is None else now
    if not isinstance(st, dict) or set(st) != set(STATEMENT_KEYS):
        return REFUSE, "bad statement"
    if st["v"] != 2 or kind not in ("send", "cancel") or st["kind"] != kind:
        return REFUSE, "wrong kind"
    if not isinstance(st["sha12"], str) or not HEX12.fullmatch(st["sha12"]) or st["sha12"] != str(sha_stem)[:12]:
        return REFUSE, "statement names a different card"
    if not isinstance(st["full_sha"], str) or not HEX64.fullmatch(st["full_sha"]) \
            or not st["full_sha"].startswith(st["sha12"]):
        return REFUSE, "bad draft hash"
    if not isinstance(st["nonce"], str) or not NONCE_RE.fullmatch(st["nonce"]):
        return REFUSE, "bad nonce"
    iat, nbf, exp = st["iat"], st["nbf"], st["exp"]
    if not (_is_int(iat) and _is_int(nbf) and _is_int(exp)):
        return REFUSE, "bad times"
    if kind == "send" and nbf - iat < UNDO_SEC:
        return REFUSE, "send without the Undo window"
    if nbf < iat or exp <= nbf or exp - iat > MAX_LIFETIME_SEC:
        return REFUSE, "bad time window"
    if exp - nbf > (SEND_VALID_SEC if kind == "send" else CANCEL_VALID_SEC):
        return REFUSE, "validity too long"
    if iat > now + MAX_SKEW_SEC:
        return REFUSE, "signed in the future (phone clock is off)"
    if now > exp:
        return REFUSE, "expired"
    if now < nbf:
        return WAIT, "Undo window still open"
    return OK, ""


# ---- the signature ----------------------------------------------------------

def load_public_key(spki_b64u: Any):
    """P-256 only, uncompressed, in the one fixed SPKI encoding."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    spki = b64u_decode(spki_b64u)
    if len(spki) != 91 or not spki.startswith(P256_SPKI_PREFIX) or spki[26] != 0x04:
        raise ValueError("only P-256 keys are accepted")
    pub = serialization.load_der_public_key(spki)
    if not isinstance(pub, ec.EllipticCurvePublicKey) or pub.curve.name != "secp256r1":
        raise ValueError("only P-256 keys are accepted")
    return pub, spki


def load_ed25519_key(spki_b64u: Any):
    """An iPhone app key: Ed25519 in its one fixed SPKI encoding."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    spki = b64u_decode(spki_b64u)
    if len(spki) != 44 or not spki.startswith(ED25519_SPKI_PREFIX):
        raise ValueError("only Ed25519 app keys are accepted")
    return Ed25519PublicKey.from_public_bytes(spki[12:]), spki


def credential_public_key(cred: Any):
    """(public key, spki) for a registry entry, by its type. Never mixes types."""
    if not isinstance(cred, dict):
        raise ValueError("bad credential")
    if cred.get("type") == NATIVE_TYPE:
        return load_ed25519_key(cred.get("public_key_spki"))
    if cred.get("type", "webauthn") != "webauthn":
        raise ValueError("unknown key type")
    return load_public_key(cred.get("public_key_spki"))


def native_signed_bytes(st: dict) -> bytes:
    """What an iPhone app key signs for one statement."""
    return NATIVE_SIGN_PREFIX + canonical_statement(st)


def native_enroll_bytes(challenge: str, credential_id: str) -> bytes:
    """What a new iPhone app key signs to prove the phone holds it."""
    return NATIVE_ENROLL_PREFIX + f"{challenge}\n{credential_id}".encode()


def _native_signature_check(cred: dict, st: dict, assertion: dict) -> tuple:
    from cryptography.exceptions import InvalidSignature
    if assertion.get("format") != NATIVE_FORMAT:
        return "wrong signature format for this phone key", {}
    try:
        sig = b64u_decode(assertion.get("signature"))
        pub, spki = load_ed25519_key(cred.get("public_key_spki"))
    except (ValueError, TypeError):
        return "malformed signature or key", {}
    if len(sig) != 64:
        return "malformed signature or key", {}
    try:
        pub.verify(sig, native_signed_bytes(st))
    except InvalidSignature:
        return "bad signature", {}
    except (ValueError, TypeError):
        return "bad signature", {}
    return "", {"sign_count": 0, "fingerprint": fingerprint(spki)}


def signature_check(cred: Any, st: dict, assertion: Any, origin: str = ORIGIN) -> tuple:
    """(reason, info). reason == "" means the phone's passkey signed this exact
    statement, with the user present and verified (Face ID or passcode)."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    if not isinstance(cred, dict) or not isinstance(assertion, dict):
        return "no signature", {}
    if cred.get("type") == NATIVE_TYPE:
        return _native_signature_check(cred, st, assertion)
    if cred.get("type", "webauthn") != "webauthn":
        return "unknown key type", {}
    try:
        auth_data = b64u_decode(assertion.get("authenticator_data"))
        cdj_raw = b64u_decode(assertion.get("client_data_json"))
        sig = b64u_decode(assertion.get("signature"))
        pub, spki = load_public_key(cred.get("public_key_spki"))
    except (ValueError, TypeError):
        return "malformed signature or key", {}
    try:
        cdj = json.loads(cdj_raw)
    except ValueError:
        return "bad client data", {}
    if not isinstance(cdj, dict) or cdj.get("type") != "webauthn.get":
        return "wrong ceremony", {}
    if cdj.get("origin") != origin:
        return "wrong origin", {}
    if cdj.get("crossOrigin") not in (None, False):
        return "cross-origin signature", {}
    if cdj.get("challenge") != b64u_encode(hashlib.sha256(canonical_statement(st)).digest()):
        return "signature is for a different draft or time", {}
    if len(auth_data) < 37:
        return "short authenticator data", {}
    if auth_data[:32] != hashlib.sha256(origin_rp_id(origin).encode()).digest():
        return "wrong relying party", {}
    flags = auth_data[32]
    if not flags & 0x01:
        return "user not present", {}
    if not flags & 0x04:
        return "Face ID not verified", {}
    try:
        pub.verify(sig, auth_data + hashlib.sha256(cdj_raw).digest(), ec.ECDSA(hashes.SHA256()))
    except InvalidSignature:
        return "bad signature", {}
    except (ValueError, TypeError):
        return "bad signature", {}
    sign_count = int.from_bytes(auth_data[33:37], "big")
    last = cred.get("sign_count", 0)
    last = last if _is_int(last) else 0
    if sign_count and last and sign_count <= last:
        return "signature counter went backwards (possible copied key)", {}
    return "", {"sign_count": sign_count, "fingerprint": fingerprint(spki)}


# ---- the anchor: Discord says Owner approved this key ------------------------

def _plain_user_message(msg: Any, user_id: str) -> bool:
    if not isinstance(msg, dict) or msg.get("webhook_id"):
        return False
    # Type 0 is a plain message, 19 a reply. Anything else (pins, joins, slash
    # command output, forwards) is never a pairing line.
    if msg.get("type", 0) not in (0, 19) or msg.get("interaction") or msg.get("interaction_metadata") \
            or msg.get("application_id") or msg.get("message_snapshots"):
        return False
    author = msg.get("author") or {}
    return str(author.get("id", "")) == user_id and not author.get("bot")


def approval_text_matches(content: Any, fp_hex: str) -> bool:
    """Owner's message must be the pairing line for this key and nothing else
    (spaces, line breaks and code ticks are ignored)."""
    if not isinstance(content, str) or len(content) > 80 or not isinstance(fp_hex, str) \
            or not HEX64.fullmatch(fp_hex):
        return False
    flat = re.sub(r"[\s`]", "", content).lower()
    return hmac.compare_digest(flat.encode(), (PAIR_PREFIX + fp_hex[:PAIR_HEX]).encode())


def approval_check(approval: Any, fp_hex: str, channel_id: str,
                   approver_id: str = APPROVER_USER_ID) -> str:
    if not isinstance(approval, dict):
        return "Owner's pairing line is gone from Discord"
    if not _plain_user_message(approval, approver_id):
        return "pairing line is not from Owner"
    if str(approval.get("channel_id", "")) != channel_id:
        return "pairing line is in the wrong channel"
    if not SNOWFLAKE.fullmatch(str(approval.get("id", ""))):
        return "bad message id"
    if not approval_text_matches(approval.get("content"), fp_hex):
        return "pairing line does not name this key"
    return ""


def anchor_check(cred: dict, fp_hex: str, fetch_message: Callable[[str, str], Any],
                 channel_id: str = ANCHOR_CHANNEL_ID, approver_id: str = APPROVER_USER_ID) -> tuple:
    """(status, reason). Re-reads Owner's pairing line from Discord; the
    registry's own status field is never trusted."""
    anchor = cred.get("anchor") if isinstance(cred, dict) else None
    approval_id = str(anchor.get("approval_message_id", "")) if isinstance(anchor, dict) else ""
    if not SNOWFLAKE.fullmatch(approval_id):
        return REFUSE, "this phone key was never paired"
    try:
        approval = fetch_message(channel_id, approval_id)
    except Transient as exc:
        return WAIT, f"could not reach Discord to confirm the phone key ({str(exc)[:80]})"
    if isinstance(approval, dict) and str(approval.get("id", "")) != approval_id:
        return REFUSE, "Discord returned a different message"
    err = approval_check(approval, fp_hex, channel_id, approver_id)
    return (REFUSE, err) if err else (OK, "")


# ---- nonces: one use, and Undo burns ------------------------------------------

def _nonce_path(nonce: str, nonce_dir: Optional[Path]) -> Path:
    if not isinstance(nonce, str) or not NONCE_RE.fullmatch(nonce):
        raise ValueError("bad nonce")
    return Path(nonce_dir or NONCE_DIR) / nonce


def burn_nonce(nonce: str, why: str, nonce_dir: Optional[Path] = None) -> bool:
    """True if this call burned it. False if it was already used or revoked."""
    path = _nonce_path(nonce, nonce_dir)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w") as f:
        f.write(f"{why} {int(time.time())}\n")
    return True


def nonce_spent(nonce: str, nonce_dir: Optional[Path] = None) -> bool:
    return _nonce_path(nonce, nonce_dir).exists()


def prune_nonces(nonce_dir: Optional[Path] = None, now: Optional[float] = None) -> None:
    """A nonce file only matters until its statement expires (10 minutes at most)."""
    folder = Path(nonce_dir or NONCE_DIR)
    cutoff = (time.time() if now is None else now) - 6 * MAX_LIFETIME_SEC
    try:
        for p in folder.iterdir():
            if NONCE_RE.fullmatch(p.name) and p.stat().st_mtime < cutoff:
                p.unlink(missing_ok=True)
    except OSError:
        pass


# ---- the registry (a cache; never the source of trust) -------------------------

def empty_registry() -> dict:
    return {"version": 2, "credentials": {}}


def load_registry(path: Optional[Path] = None) -> dict:
    p = Path(path or REGISTRY_FILE)
    try:
        data = json.loads(p.read_text())
    except FileNotFoundError:
        return empty_registry()
    if not isinstance(data, dict) or data.get("version") != 2 or not isinstance(data.get("credentials"), dict):
        raise ValueError("passkey registry malformed")
    return data


@contextlib.contextmanager
def registry_update(path: Optional[Path] = None):
    """Read, change and write the registry under one lock (bridge and daemon both write)."""
    p = Path(path or REGISTRY_FILE)
    p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock = p.with_name(p.name + ".lock")
    fd = os.open(lock, os.O_WRONLY | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        data = load_registry(p)
        yield data
        tmp = p.with_name(f".{p.name}.{os.getpid()}.{time.time_ns()}.tmp")
        tfd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(tfd, "w") as f:
            json.dump(data, f, indent=1, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)
    finally:
        os.close(fd)


def phone_send_off(off_file: Optional[Path] = None) -> bool:
    return Path(off_file or OFF_FILE).exists()


# ---- the one decision the daemon asks for --------------------------------------

def verify_record(rec: Any, kind: str, sha_stem: str, *, fetch_message: Callable[[str, str], Any],
                  registry_path: Optional[Path] = None,
                  nonce_dir: Optional[Path] = None, off_file: Optional[Path] = None,
                  origin: str = ORIGIN, channel_id: str = ANCHOR_CHANNEL_ID,
                  approver_id: str = APPROVER_USER_ID, now: Optional[float] = None) -> tuple:
    """(status, reason, info) for one record from the bridge.

    OK      genuine: signed on a paired phone for this exact draft, in its time
            window, nonce burned by this call. The caller may act once.
    WAIT    nothing wrong yet (Undo window open, or Discord unreachable). Leave
            the record where it is and ask again.
    REFUSE  never act on this record.
    """
    if phone_send_off(off_file):
        return REFUSE, "phone sending is switched off", {}
    if not isinstance(rec, dict):
        return REFUSE, "bad record", {}
    st = rec.get("statement")
    status, reason = statement_check(st, kind, sha_stem, now)
    if status == REFUSE:
        return REFUSE, reason, {}
    assertion = rec.get("assertion")
    cred_id = assertion.get("credential_id") if isinstance(assertion, dict) else None
    try:
        registry = load_registry(registry_path)
    except (ValueError, OSError):
        return REFUSE, "passkey registry unreadable", {}
    cred = registry["credentials"].get(cred_id) if isinstance(cred_id, str) else None
    if not isinstance(cred, dict):
        return REFUSE, "this phone key is not enrolled", {}
    if cred.get("status") == "revoked":
        return REFUSE, "this phone key was revoked", {}
    try:
        sig_err, info = signature_check(cred, st, assertion, origin)
    except ImportError:
        return REFUSE, "signature library missing on this computer", {}
    if sig_err:
        return REFUSE, sig_err, {}
    try:
        if nonce_spent(st["nonce"], nonce_dir):
            return REFUSE, "already used or undone", {}
    except (ValueError, OSError):
        return REFUSE, "nonce check failed", {}
    if status == WAIT:
        return WAIT, reason, {}
    a_status, a_reason = anchor_check(cred, info["fingerprint"], fetch_message, channel_id, approver_id)
    if a_status != OK:
        return a_status, a_reason, {}
    try:
        if not burn_nonce(st["nonce"], f"used:{kind}:{st['sha12']}", nonce_dir):
            return REFUSE, "already used or undone", {}
    except (ValueError, OSError):
        return REFUSE, "nonce check failed", {}
    if info["sign_count"]:
        try:
            with registry_update(registry_path) as data:
                live = data["credentials"].get(cred_id)
                if isinstance(live, dict):
                    live["sign_count"] = info["sign_count"]
        except (ValueError, OSError):
            pass
    return OK, "", {"credential_id": cred_id, "label": str(cred.get("label", ""))[:40],
                    "fingerprint": info["fingerprint"], "full_sha": st["full_sha"]}


def precheck(proof: Any, kind: str, sha12: str, full_sha: str, *, registry_path: Optional[Path] = None,
             nonce_dir: Optional[Path] = None, origin: str = ORIGIN, now: Optional[float] = None) -> str:
    """Bridge side, at tap time: early feedback only. Burns nothing and trusts
    nothing; the daemon decides again with Discord. Returns "" or the reason."""
    if not isinstance(proof, dict):
        return "Face ID signature missing"
    st = proof.get("statement")
    status, reason = statement_check(st, kind, sha12, now)
    if status == REFUSE:
        return reason
    if st["full_sha"] != full_sha:
        return "signature is for a different draft"
    now = time.time() if now is None else now
    if abs(st["iat"] - now) > TAP_SKEW_SEC:
        return "phone clock is off by more than a few seconds"
    assertion = proof.get("assertion")
    cred_id = assertion.get("credential_id") if isinstance(assertion, dict) else None
    try:
        cred = load_registry(registry_path)["credentials"].get(cred_id) if isinstance(cred_id, str) else None
    except (ValueError, OSError):
        return "passkey registry unreadable"
    if not isinstance(cred, dict) or cred.get("status") != "active":
        return "this phone is not paired for Face ID Send"
    try:
        sig_err, _ = signature_check(cred, st, assertion, origin)
    except ImportError:
        return "signature library missing on this computer"
    if sig_err:
        return sig_err
    try:
        if nonce_spent(st["nonce"], nonce_dir):
            return "already used or undone"
    except (ValueError, OSError):
        return "nonce check failed"
    return ""


# ---- pairing: the daemon posts a notice and looks for Owner's pairing line ------

def card_text(label: str) -> str:
    """The notice in the Feed thread. It carries no code on purpose: the only
    thing Owner ever pastes is the line their own phone copied."""
    safe = re.sub(r"[^A-Za-z0-9 ._-]", "", str(label))[:40] or "phone"
    return ("**Feed: a phone asked to approve sends with Face ID**\n"
            f"Device: {safe}\n"
            "If you just set this up: paste the pairing line your phone copied, here in this thread.\n"
            "Only ever paste a line that your own phone copied, never one shown in a message.\n"
            "If you did not set this up, ignore this. The request expires in 15 minutes.")


def _cards_allowed(now: float, log_path: Optional[Path]) -> bool:
    p = Path(log_path or CARD_LOG)
    try:
        times = [t for t in json.loads(p.read_text()) if isinstance(t, (int, float)) and t > now - 3600]
    except (OSError, ValueError):
        times = []
    if len(times) >= MAX_CARDS_PER_HOUR:
        return False
    times.append(now)
    p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = p.with_name(f".{p.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(times))
    os.replace(tmp, p)
    return True


def enrollment_sweep(*, fetch_message: Callable[[str, str], Any], fetch_after: Callable[[str, str], Any],
                     post_message: Callable[[str, str], str],
                     registry_path: Optional[Path] = None, card_log: Optional[Path] = None,
                     off_file: Optional[Path] = None,
                     channel_id: str = ANCHOR_CHANNEL_ID, approver_id: str = APPROVER_USER_ID,
                     now: Optional[float] = None) -> list:
    """One pass over pending keys. Posts the notice once per key, then looks for
    Owner's pairing line. Returns notes for the log. Never raises.

    Nothing here decides trust: a key this marks "active" is checked against
    Discord again on every use."""
    now = time.time() if now is None else now
    notes: list = []
    try:
        registry = load_registry(registry_path)
    except (ValueError, OSError) as exc:
        return [f"registry unreadable: {exc}"]
    pending = {k: v for k, v in registry["credentials"].items()
               if isinstance(v, dict) and v.get("status") == "pending"}
    if not pending:
        return notes
    changes: dict = {}
    for cred_id, cred in pending.items():
        created = cred.get("created_at_unix", 0)
        created = created if isinstance(created, (int, float)) and not isinstance(created, bool) else 0
        anchor = dict(cred.get("anchor")) if isinstance(cred.get("anchor"), dict) else {}
        try:
            _, spki = credential_public_key(cred)
        except (ValueError, TypeError, ImportError):
            changes[cred_id] = {"status": "rejected"}
            continue
        fp = fingerprint(spki)
        if now - created > PAIR_WINDOW_SEC + 60 or created > now + MAX_SKEW_SEC:
            changes[cred_id] = {"status": "expired"}
            notes.append(f"pairing expired for key {fp[:12]}")
            continue
        change: dict = {}
        if not SNOWFLAKE.fullmatch(str(anchor.get("card_message_id", ""))) and not anchor.get("card_skipped"):
            # The notice is a courtesy. Pairing works without it.
            new_id = ""
            if _cards_allowed(now, card_log):
                try:
                    new_id = str(post_message(channel_id, card_text(cred.get("label", ""))) or "")
                except Exception:  # noqa: BLE001
                    new_id = ""
            if SNOWFLAKE.fullmatch(new_id):
                anchor["card_message_id"] = new_id
                notes.append(f"pairing notice posted for key {fp[:12]}")
            else:
                anchor["card_skipped"] = True
                notes.append("pairing notice not posted (rate limit or Discord trouble)")
            change["anchor"] = dict(anchor, channel_id=channel_id)
        # Where to start reading is only a search hint; trust comes from the
        # message itself (author and text), checked again in anchor_check.
        # Always start just before the key was made, never at the notice: Owner
        # can paste the line before the notice posts (if the pairing line arrives
        # seconds before the notice, starting at the notice would miss it).
        cursor = snowflake_at((created - 120) * 1000)
        later: list = []
        try:
            for _ in range(4):
                page = sorted((m for m in (fetch_after(channel_id, cursor) or [])
                               if isinstance(m, dict) and SNOWFLAKE.fullmatch(str(m.get("id", "")))),
                              key=lambda m: int(m["id"]))
                later.extend(page)
                if len(page) < 50:
                    break
                cursor = str(page[-1]["id"])
        except Exception:  # noqa: BLE001 - Discord trouble: try again next pass
            pass
        for msg in later:
            if not (isinstance(msg, dict) and _plain_user_message(msg, approver_id)
                    and approval_text_matches(msg.get("content"), fp)):
                continue
            trial = dict(cred, anchor=dict(anchor, channel_id=channel_id,
                                           approval_message_id=str(msg.get("id", ""))))
            status, reason = anchor_check(trial, fp, fetch_message, channel_id, approver_id)
            if status == OK:
                change = {"status": "active", "anchor": trial["anchor"], "paired_at_unix": int(now)}
                off = " Phone sending is still switched off on this computer." if phone_send_off(off_file) else ""
                try:
                    post_message(channel_id, "Paired. This phone can now approve sends with Face ID."
                                 f"{off} To unpair it later, delete your pairing line above.")
                except Exception:  # noqa: BLE001
                    pass
                notes.append(f"paired key {fp[:12]}")
                break
            notes.append(f"pairing line did not hold up: {reason}")
        if change:
            changes[cred_id] = change
    if changes:
        try:
            with registry_update(registry_path) as data:
                for cred_id, change in changes.items():
                    live = data["credentials"].get(cred_id)
                    if isinstance(live, dict) and live.get("status") == "pending":
                        live.update(change)
        except (ValueError, OSError) as exc:
            notes.append(f"registry write failed: {exc}")
    return notes


# ---- operator commands ---------------------------------------------------------

def _cli(argv: list) -> int:
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "list":
        for cred_id, c in load_registry()["credentials"].items():
            print(f"{c.get('status', '?'):8} {str(c.get('label', ''))[:20]:20} "
                  f"{str(c.get('fingerprint', ''))[:16]} {cred_id[:16]}")
        print("phone sending:", "OFF" if phone_send_off() else "on")
        return 0
    if cmd == "revoke-all":
        n = 0
        with registry_update() as data:
            for c in data["credentials"].values():
                if isinstance(c, dict) and c.get("status") in ("active", "pending"):
                    c["status"], n = "revoked", n + 1
        print(f"revoked {n} phone key(s) in the local list")
        print("The local list is only a cache. To unpair a phone for good, delete the "
              "pairing line you typed in the Feed thread: without it no key is trusted.")
        return 0
    print("usage: phone_passkey.py list | revoke-all")
    return 2


if __name__ == "__main__":
    sys.exit(_cli(sys.argv))
