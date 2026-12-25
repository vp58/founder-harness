#!/usr/bin/env python3
"""Post a message to a Microsoft Teams channel. OUTBOUND, APPROVAL-GATED.

P0: this posts to a real workspace as Owner, visible to colleagues. It is
subject to the same gate as the Slack and Gmail send paths. Do not call it
without Owner's explicit approval of the exact draft, via the
`send sha:<12-char-prefix>` token. --dry-run needs no approval.

  python3 send_channel_message.py --team-id <id> --channel-id <id> \
      --message "text" [--subject "..."] [--reply-to <messageId>] \
      [--html] [--images a.png,b.png] [--dry-run] [--approval-sha <prefix>] \
      [--refresh-keychain-account <account>] [--tenant-id <id>] [--client-id <id>] \
      [--validate-only]

Daemon path: request_approval.py --send-operation teams_post
stages this exact argv plus --approval-sha; the marker-watcher executes it after
Owner clicks Approve or types the token. --validate-only runs every local
pre-send check (sha match, images present, credential account named and present
in the Keychain) and exits WITHOUT any network call, so the approval button is
never shown for a send that would fail after the click.

Credential references are Keychain ACCOUNT NAMES only. No secret value ever
enters argv, the pending file, or a log. An empty --refresh-keychain-account is
an rc=2 refusal, mirroring the Slack gate's empty-token-account failure class.
"""
import argparse
import base64
import hashlib
import html as html_mod
import json
import mimetypes
import os
import sys

RC_REFUSED = 2


def draft_sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def apply_credential_env(a):
    """Export the credential/tenant references BEFORE graph_auth is imported.

    graph_auth.py reads MS_GRAPH_* at import time, so these must be set first.
    Only account names and public ids are exported, never a secret.
    """
    if a.refresh_keychain_account is not None:
        account = a.refresh_keychain_account.strip()
        if not account:
            print("REFUSED: --refresh-keychain-account is empty. The Graph refresh "
                  "token Keychain account name is required (e.g. "
                  "microsoft-teams-signin). Nothing sent.", file=sys.stderr)
            sys.exit(RC_REFUSED)
        os.environ["MS_GRAPH_REFRESH_ACCOUNT"] = account
    if a.tenant_id:
        os.environ["MS_GRAPH_TENANT_ID"] = a.tenant_id
    if a.client_id:
        os.environ["MS_GRAPH_CLIENT_ID"] = a.client_id
    if a.scopes:
        os.environ["MS_GRAPH_SCOPES"] = a.scopes


def build_body(a, images):
    if images:
        # Inline images: HTML body referencing hostedContents by temporaryId.
        paras = "".join(f"<p>{html_mod.escape(line)}</p>" if line else "<p>&nbsp;</p>"
                        for line in a.message.split("\n"))
        imgs = "".join(f'<p><img src="../hostedContents/{i}/$value" '
                       f'style="max-width:100%"></p>' for i in range(1, len(images) + 1))
        hosted = []
        for i, img in enumerate(images, 1):
            ctype = mimetypes.guess_type(img)[0] or "image/png"
            with open(img, "rb") as fh:
                b64 = base64.b64encode(fh.read()).decode()
            hosted.append({"@microsoft.graph.temporaryId": str(i),
                           "contentBytes": b64, "contentType": ctype})
        body = {"body": {"contentType": "html", "content": paras + imgs},
                "hostedContents": hosted}
    else:
        body = {"body": {"contentType": "html" if a.html else "text",
                         "content": a.message}}
    if a.subject:
        body["subject"] = a.subject
    return body


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--team-id", required=True)
    p.add_argument("--channel-id", required=True)
    p.add_argument("--message", required=True)
    p.add_argument("--subject")
    p.add_argument("--reply-to", help="parent messageId, to reply in a thread")
    p.add_argument("--html", action="store_true",
                   help="send as HTML instead of plain text")
    p.add_argument("--images", default="",
                   help="comma-separated local image paths, posted inline via "
                        "hostedContents (Graph caps the whole message around 4MB, "
                        "so downscale first). Forces HTML body.")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--approval-sha",
                   help="12-char prefix of sha256(--message), from Owner")
    p.add_argument("--refresh-keychain-account", default=None,
                   help="Keychain ACCOUNT NAME holding the Graph refresh token "
                        "(harness-secret service). Name only, never a value. "
                        "Empty string is refused with rc=2.")
    p.add_argument("--tenant-id", default="", help="Entra tenant id (public id).")
    p.add_argument("--client-id", default="", help="Graph public client id (public id).")
    p.add_argument("--scopes", default="", help="Space-separated delegated scopes.")
    p.add_argument("--validate-only", action="store_true",
                   help="Run every local pre-send check and exit without any "
                        "network call. Used by request_approval.py preflight.")
    a = p.parse_args()

    apply_credential_env(a)

    full = draft_sha(a.message)
    images = [x.strip() for x in a.images.split(",") if x.strip()]
    for img in images:
        if not os.path.isfile(img) or os.path.getsize(img) == 0:
            print(f"REFUSED: image missing or empty: {img}", file=sys.stderr)
            sys.exit(RC_REFUSED)
    if a.dry_run:
        print(json.dumps({"would_post_to": f"{a.team_id}/{a.channel_id}",
                          "reply_to": a.reply_to, "subject": a.subject,
                          "chars": len(a.message), "draft_sha": full,
                          "images": images,
                          "images_bytes": sum(os.path.getsize(i) for i in images),
                          "approval_token": f"send sha:{full[:12]}"}, indent=2))
        return
    if not a.approval_sha:
        print("REFUSED: outbound Teams post requires --approval-sha.\n"
              "Agents stage a card instead: request_approval.py --no-wait --send-operation teams_post\n"
              "Re-run with --dry-run to preview without approval.", file=sys.stderr)
        sys.exit(RC_REFUSED)
    approved = a.approval_sha.replace("send sha:", "").strip().lower()
    if len(approved) < 12 or not full.startswith(approved):
        print(f"REFUSED: approval sha mismatch. Draft is {full[:12]}, "
              "so the approved text is not this text.", file=sys.stderr)
        sys.exit(RC_REFUSED)

    # Import after the env is set: graph_auth reads MS_GRAPH_* at import time.
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import graph_auth  # noqa: E402
    import keychain  # noqa: E402

    if a.validate_only:
        # Fail closed on a missing credential WITHOUT any network call. Reads
        # the Keychain item by account name only; the value is never printed.
        account = graph_auth.REFRESH_ACCOUNT
        try:
            present = keychain.get(account) is not None
        except OSError as exc:
            print(f"REFUSED: Keychain read failed for '{account}': {exc}",
                  file=sys.stderr)
            sys.exit(RC_REFUSED)
        if not present:
            print(f"REFUSED: no Graph refresh token stored under Keychain "
                  f"account '{account}'. Run graph_auth.py signin first.",
                  file=sys.stderr)
            sys.exit(RC_REFUSED)
        body = build_body(a, images)
        print(json.dumps({
            "validated": True,
            "would_post_to": f"{a.team_id}/{a.channel_id}",
            "reply_to": a.reply_to,
            "subject": a.subject,
            "chars": len(a.message),
            "draft_sha": full,
            "images": images,
            "body_bytes": len(json.dumps(body).encode()),
            "refresh_keychain_account": account,
            "tenant_id": graph_auth.TENANT_ID,
        }, indent=2))
        return

    body = build_body(a, images)
    base = f"/teams/{a.team_id}/channels/{a.channel_id}/messages"
    path = f"{base}/{a.reply_to}/replies" if a.reply_to else base
    r = graph_auth.graph_post(path, body, graph_auth.get_access_token())
    print(json.dumps({"id": r.get("id"), "webUrl": r.get("webUrl"),
                      "createdDateTime": r.get("createdDateTime")}, indent=2))


if __name__ == "__main__":
    main()
