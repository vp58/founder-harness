#!/usr/bin/env python3
"""File-and-clear executor for the inbox auto-triage pipeline.

WHAT THIS IS
------------
When the owner enables automatic document filing, the rule applies to any
inbound email whose ONLY needed action is to file a document for the record (a
signed agreement, a tax or investment statement, a title, an executed contract, an
insurance or government letter, a receipt kept for records, etc.) should be filed
to Google Drive and cleared from the inbox, for ANY document type, property, or
scenario, not a hardcoded real-estate or tax list.

The DECISION of whether an email is a no-action document is made by the phase-2
intent judge (phase2-intent-judge.py, routed through agent_failover.py so it works
even when Codex is rate-limited). This module performs the FILING once the judge
has said file-and-clear and proposed a destination category + entity.

WHAT IT DOES (live mode)
------------------------
1. Downloads EVERY attachment on the thread via the Gmail API (gws), and makes a
   best-effort headless fetch of direct document links in the body.
2. Resolves the Google Drive destination by an inferred taxonomy under a single
   Documents root: Documents / <Category> / <Entity>. It REUSES an existing
   matching folder when present and CREATES a sensibly named one when the
   type/property/scenario is new. It never dumps at Drive root.
3. Uploads each captured document with a descriptive filename and VERIFIES each
   upload landed (real fileId + webViewLink) before the caller archives the email.
4. Returns a structured result the caller uses to write a Morning Brief FYI line
   and then archive the source email (never delete).

FAIL CLOSED
-----------
If NO document can be captured (no attachment and no reachable link), or any
upload cannot be verified, the result is ok=False and the caller keeps the email
in the inbox. A failure can only leave mail in the inbox, never archive the only
copy of a document that was not safely filed. This module never deletes mail,
never changes Drive sharing/permissions, and never forwards anything.
"""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
# Local staging for downloaded documents. Under Attachments (gitignored), never
# committed to git. Cleaned opportunistically by the OS temp policy; we do not
# rely on it after the upload is verified.
STAGING_ROOT = VAULT / "x_System/Attachments/triage-filing"

# The single Drive root every filed document lives under. Category and entity
# subfolders hang off this so routing generalizes without a hardcoded list.
DOCUMENTS_ROOT_NAME = "Documents"

# Best-effort link following is bounded so a slow or auth-walled link cannot wedge
# the run. Attachments are the primary path; links are a bonus.
LINK_FETCH_TIMEOUT_SEC = 20
MAX_LINKS_PER_EMAIL = 5
MAX_DOC_BYTES = 40 * 1024 * 1024  # skip anything implausibly large for a document

# Document-like content types we accept from a link fetch. An HTML login/portal
# page is NOT a document and is skipped (the email stays in the inbox unless an
# attachment was captured).
DOC_CONTENT_TYPES = (
    "application/pdf",
    "application/msword",
    "application/vnd.openxmlformats",
    "application/vnd.ms-excel",
    "application/vnd.ms-powerpoint",
    "application/octet-stream",
    "image/",
    "text/csv",
)

_URL_RE = re.compile(r"https?://[^\s<>\"')]+", re.IGNORECASE)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _safe_name(s: str, default: str = "document") -> str:
    """Filesystem/Drive-safe name segment. No slashes, bounded length."""
    s = (s or "").strip()
    s = re.sub(r"[\\/\x00-\x1f]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip().strip(".")
    s = s[:120].strip()
    return s or default


def _drive(config: Path, args: list[str], upload: str | None = None,
           body: dict | None = None) -> dict:
    env = os.environ.copy()
    env["GOOGLE_WORKSPACE_CLI_CONFIG_DIR"] = str(config)
    cmd = ["__HARNESS_HOME__/x_System/Scripts/gws", "drive", *args]
    if body is not None:
        cmd.extend(["--json", json.dumps(body)])
    if upload is not None:
        cmd.extend(["--upload", upload])
    proc = subprocess.run(cmd, capture_output=True, text=True, env=env)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "").strip()[:300])
    if not proc.stdout.strip():
        return {}
    return json.loads(proc.stdout)


def _gmail(config: Path, args: list[str]) -> dict:
    env = os.environ.copy()
    env["GOOGLE_WORKSPACE_CLI_CONFIG_DIR"] = str(config)
    cmd = ["__HARNESS_HOME__/x_System/Scripts/gws", "gmail", *args]
    proc = subprocess.run(cmd, capture_output=True, text=True, env=env)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "").strip()[:300])
    if not proc.stdout.strip():
        return {}
    return json.loads(proc.stdout)


# ---------------------------------------------------------------------------
# Drive folder taxonomy: resolve-or-create, never root.
# ---------------------------------------------------------------------------
def _find_child_folder(config: Path, name: str, parent_id: str) -> str | None:
    q = (
        "mimeType='application/vnd.google-apps.folder' and trashed=false "
        f"and name='{name.replace(chr(39), chr(92) + chr(39))}' "
        f"and '{parent_id}' in parents"
    )
    params = {
        "q": q,
        "spaces": "drive",
        "fields": "files(id,name)",
        "pageSize": 10,
        "supportsAllDrives": True,
        "includeItemsFromAllDrives": True,
    }
    data = _drive(config, ["files", "list", "--params", json.dumps(params)])
    files = data.get("files", [])
    return files[0]["id"] if files else None


def _create_child_folder(config: Path, name: str, parent_id: str) -> str:
    body = {
        "name": name,
        "mimeType": "application/vnd.google-apps.folder",
        "parents": [parent_id],
    }
    data = _drive(
        config,
        ["files", "create", "--params", json.dumps({"supportsAllDrives": True})],
        body=body,
    )
    return data["id"]


def resolve_or_create_folder(config: Path, name: str, parent_id: str) -> str:
    return _find_child_folder(config, name, parent_id) or _create_child_folder(
        config, name, parent_id
    )


def _thread_sender(thread: dict) -> str:
    """The From address of the thread's first message (best effort, never raises)."""
    try:
        for h in thread["messages"][0]["payload"]["headers"]:
            if h.get("name", "").lower() == "from":
                return h.get("value", "")
    except Exception:
        pass
    return ""


def taxonomy_path(category: str, entity: str) -> list[str]:
    """The folder chain under the Documents root. Generalizes to any new type or
    property: Documents / <Category> / <Entity>. Missing pieces get sane defaults
    so nothing ever lands at the Drive root."""
    parts = [DOCUMENTS_ROOT_NAME, _safe_name(category, "Misc")]
    ent = _safe_name(entity, "")
    if ent:
        parts.append(ent)
    return parts


def resolve_destination_folder(
    config: Path,
    category: str,
    entity: str,
    *,
    account: str = "personal",
    subject: str = "",
    sender: str = "",
    doc_date: str = "",
    files: list[str] | None = None,
    jurisdiction_hint: str = "",
    use_structure: bool = True,
) -> tuple[str, str]:
    """Resolve (or create) the destination folder. Returns (folder_id, human_path).

    STRUCTURE-AWARE FIRST. Use the existing Drive structure to infer where
    things belong (e.g. `Finance/Tax/YYYY`, `Operations/Active
    Contracts/...`). Filing every document into a self-invented
    `Documents/<Category>/<Entity>` tree was "filed to Drive" but not "filed
    correctly", and it accumulated near-duplicate per-entity folders. So we ask
    `drive_destination.resolve()` to match this document against the folders that
    ACTUALLY exist, and only fall back to the historical flat taxonomy when the
    Drive has nothing that fits. See drive_destination.py for the full design.

    Fail-safe: any error in the resolver degrades to the original behavior.
    """
    if use_structure:
        try:
            import importlib.util

            p = Path(__file__).resolve().parent / "drive_destination.py"
            spec = importlib.util.spec_from_file_location("drive_destination", p)
            dd = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(dd)
            res = dd.resolve(
                account=account, config=config, category=category, entity=entity,
                subject=subject, sender=sender, doc_date=doc_date,
                files=files or [], jurisdiction_hint=jurisdiction_hint,
            )
            if res.get("folder_id"):
                dd.remember_destination(account, category, entity,
                                        res["folder_id"], res["folder_path"],
                                        res.get("source", ""))
                return res["folder_id"], res["folder_path"]
        except Exception:
            pass

    parent = "root"
    parts = taxonomy_path(category, entity)
    for seg in parts:
        parent = resolve_or_create_folder(config, seg, parent)
    # Remember the created destination too, so the next document for the same
    # entity lands here instead of re-deriving a slightly different folder name.
    try:
        import importlib.util

        p = Path(__file__).resolve().parent / "drive_destination.py"
        spec = importlib.util.spec_from_file_location("drive_destination", p)
        dd = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(dd)
        dd.remember_destination(account, category, entity, parent,
                                "/".join(parts), "created")
    except Exception:
        pass
    return parent, "/".join(parts)


# ---------------------------------------------------------------------------
# Document capture: attachments (primary) + best-effort headless link fetch.
# ---------------------------------------------------------------------------
def _iter_attachment_parts(payload: dict):
    """Yield (filename, mime, message_id, attachment_id) for every attachment
    part in a Gmail message payload (recurses into multipart)."""
    if not isinstance(payload, dict):
        return
    filename = payload.get("filename") or ""
    body = payload.get("body") or {}
    att_id = body.get("attachmentId")
    if filename and att_id:
        yield filename, payload.get("mimeType", ""), att_id
    for part in payload.get("parts", []) or []:
        yield from _iter_attachment_parts(part)


def download_thread_attachments(config: Path, thread: dict, staging: Path) -> list[Path]:
    saved: list[Path] = []
    for msg in thread.get("messages", []) or []:
        mid = msg.get("id")
        payload = msg.get("payload", {}) or {}
        for filename, _mime, att_id in _iter_attachment_parts(payload):
            try:
                params = {"userId": "me", "messageId": mid, "id": att_id}
                data = _gmail(
                    config,
                    ["users", "messages", "attachments", "get",
                     "--params", json.dumps(params)],
                )
                b64 = data.get("data", "")
                if not b64:
                    continue
                raw = base64.urlsafe_b64decode(b64 + "=" * (-len(b64) % 4))
                if not raw or len(raw) > MAX_DOC_BYTES:
                    continue
                out = staging / _safe_name(filename, "attachment")
                out.write_bytes(raw)
                saved.append(out)
            except Exception:
                # A single unreadable attachment does not abort the others. If we
                # end up with zero captured docs the caller fails closed.
                continue
    return saved


def follow_document_links(body_text: str, staging: Path) -> list[Path]:
    """Best-effort headless fetch of direct document links. Skips anything that is
    not a document content type (an HTML login/portal page is not a document)."""
    saved: list[Path] = []
    urls = []
    for u in _URL_RE.findall(body_text or ""):
        u = u.rstrip(".,);]")
        if u not in urls:
            urls.append(u)
        if len(urls) >= MAX_LINKS_PER_EMAIL:
            break
    for i, url in enumerate(urls):
        try:
            head = subprocess.run(
                ["curl", "-sIL", "--max-time", str(LINK_FETCH_TIMEOUT_SEC), url],
                capture_output=True, text=True,
            )
            ctype = ""
            for ln in head.stdout.splitlines():
                if ln.lower().startswith("content-type:"):
                    ctype = ln.split(":", 1)[1].strip().lower()
            if not any(ctype.startswith(t) or t in ctype for t in DOC_CONTENT_TYPES):
                continue
            ext = ".pdf" if "pdf" in ctype else ""
            out = staging / _safe_name(f"linked-document-{i + 1}{ext}", f"linked-{i + 1}")
            dl = subprocess.run(
                ["curl", "-sL", "--max-time", str(LINK_FETCH_TIMEOUT_SEC),
                 "--max-filesize", str(MAX_DOC_BYTES), "-o", str(out), url],
                capture_output=True, text=True,
            )
            if dl.returncode == 0 and out.exists() and out.stat().st_size > 0:
                saved.append(out)
        except Exception:
            continue
    return saved


# ---------------------------------------------------------------------------
# Upload + verify.
# ---------------------------------------------------------------------------
def upload_file(config: Path, path: Path, folder_id: str, display_name: str) -> dict:
    body = {"name": display_name, "parents": [folder_id]}
    data = _drive(
        config,
        ["files", "create", "--params", json.dumps({"supportsAllDrives": True})],
        upload=str(path),
        body=body,
    )
    file_id = data.get("id")
    if not file_id:
        raise RuntimeError("upload returned no fileId")
    # Verify: independently GET the file back and read its link. Only a verified
    # file counts, so a silent upload failure can never lead to an archive.
    got = _drive(
        config,
        ["files", "get", "--params", json.dumps(
            {"fileId": file_id, "fields": "id,name,webViewLink",
             "supportsAllDrives": True})],
    )
    link = got.get("webViewLink") or f"https://drive.google.com/file/d/{file_id}/view"
    if got.get("id") != file_id:
        raise RuntimeError("upload verification mismatch")
    return {"name": display_name, "file_id": file_id, "link": link}


def plan(category: str, entity: str) -> str:
    """Shadow-mode helper: the human-readable destination path WITHOUT touching
    Drive. Used to log/brief what a live run WOULD do."""
    return "/".join(taxonomy_path(category, entity))


def file_and_clear(
    *,
    account: str,
    config: Path,
    thread: dict,
    subject: str,
    category: str,
    entity: str,
    body_text: str,
    run_date: str,
) -> dict:
    """Download the thread's documents and file them to the taxonomy folder.

    Returns:
      {"ok": bool, "reason": str, "folder_path": str, "folder_id": str|None,
       "files": [{"name","file_id","link"}, ...]}
    ok=True ONLY when at least one document was captured AND every upload verified.
    The caller archives the source email ONLY when ok is True.
    """
    staging = STAGING_ROOT / run_date / _safe_name(str(thread.get("id", "thread")), "thread")
    try:
        staging.mkdir(parents=True, exist_ok=True)
    except Exception as exc:
        return {"ok": False, "reason": f"staging mkdir failed: {exc}",
                "folder_path": "", "folder_id": None, "files": []}

    docs: list[Path] = []
    try:
        docs.extend(download_thread_attachments(config, thread, staging))
    except Exception as exc:
        return {"ok": False, "reason": f"attachment download failed: {exc}",
                "folder_path": "", "folder_id": None, "files": []}
    if not docs:
        # No attachment. Try links, best effort.
        try:
            docs.extend(follow_document_links(body_text, staging))
        except Exception:
            pass
    if not docs:
        # NOTHING TO FILE. There is no attachment and no reachable/downloadable
        # document link. This is the login-gated "your X is now available" /
        # notice-available class (e.g. "your account notices are now available",
        # "your statement is ready to view", "you have a new secure message").
        # There is genuinely no document to file, so file-and-clear cannot run.
        # We surface this with the structured `no_document` flag (NOT a string
        # match) so the caller can distinguish it from a real document that failed
        # to upload: a NOTICE that needs no action routes to
        # the brief Notifications lane and clears the inbox (the brief line is the
        # durable record). A genuine document that failed to upload/verify (below)
        # keeps `no_document` absent/false and still fails closed to eyes-on, so
        # the never-archive-without-a-filed-copy guardrail is untouched for real
        # documents. The judge already ruled this email NO-ACTION (disposition
        # archive) before it ever reached file-and-clear, so routing it to the
        # brief cannot archive an action-required email.
        return {"ok": False, "no_document": True,
                "reason": "no document captured (no attachment, no reachable link)",
                "folder_path": "", "folder_id": None, "files": []}

    try:
        folder_id, folder_path = resolve_destination_folder(
            config, category, entity,
            account=account, subject=subject, sender=_thread_sender(thread),
            doc_date=run_date, files=[p.name for p in docs],
            jurisdiction_hint=f"{category} {entity} {subject}",
        )
    except Exception as exc:
        return {"ok": False, "reason": f"folder resolve/create failed: {exc}",
                "folder_path": "", "folder_id": None, "files": []}

    subj = _safe_name(subject, "document")
    uploaded: list[dict] = []
    for idx, p in enumerate(docs):
        stem = _safe_name(p.name, f"document-{idx + 1}")
        display = f"{run_date} {subj} - {stem}" if subj not in stem else f"{run_date} {stem}"
        display = _safe_name(display, stem)
        try:
            uploaded.append(upload_file(config, p, folder_id, display))
        except Exception as exc:
            # A failed/unverified upload fails the whole email closed: do not
            # archive when any document did not land safely.
            return {"ok": False, "reason": f"upload/verify failed for {p.name}: {exc}",
                    "folder_path": folder_path, "folder_id": folder_id, "files": uploaded}

    return {"ok": True, "reason": f"filed {len(uploaded)} document(s)",
            "folder_path": folder_path, "folder_id": folder_id, "files": uploaded}


if __name__ == "__main__":
    # Smoke helper: resolve/create a folder and upload one local file to prove the
    # live path end to end WITHOUT touching any inbox mail.
    import argparse

    ap = argparse.ArgumentParser(description="file-and-clear smoke test (Drive only).")
    ap.add_argument("--account", choices=["personal", "work"], default="personal")
    ap.add_argument("--category", default="Test")
    ap.add_argument("--entity", default="AutoFile Smoke")
    ap.add_argument("--file", required=True, help="local file to upload")
    args = ap.parse_args()
    cfg = Path.home() / (".config/gws-personal" if args.account == "personal" else ".config/gws-work")
    fid, fpath = resolve_destination_folder(cfg, args.category, args.entity)
    res = upload_file(cfg, Path(args.file), fid, f"{_now()[:10]} smoke {_safe_name(Path(args.file).name)}")
    print(json.dumps({"folder_path": fpath, "folder_id": fid, "uploaded": res}, indent=2))
