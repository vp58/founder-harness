import importlib.util
import io
import json
import unittest
from pathlib import Path
from urllib import error

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/hubspot_transcript.py"
SPEC = importlib.util.spec_from_file_location("hubspot_transcript", SCRIPT)
hubspot = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
SPEC.loader.exec_module(hubspot)


def _http_error_opener(code: int, body: bytes):
    def opener(req):
        raise error.HTTPError(req.full_url, code, "error", hdrs=None, fp=io.BytesIO(body))

    return opener


class AuthResolutionTests(unittest.TestCase):
    def test_pat_is_preferred_when_present(self):
        secrets = {hubspot.PAT_ACCOUNT: "pat-na1-value"}

        def secret_reader(account, required=True):
            return secrets.get(account)

        def requester(method, path, **kwargs):
            raise AssertionError("No network call expected for PAT auth")

        token = hubspot.resolve_access_token(
            secret_reader=secret_reader, requester=requester
        )
        self.assertEqual(token, "pat-na1-value")

    def test_refresh_token_is_exchanged_without_persisting(self):
        secrets = {
            hubspot.REFRESH_TOKEN_ACCOUNT: "refresh-value",
            hubspot.CLIENT_ID_ACCOUNT: "client-value",
            hubspot.CLIENT_SECRET_ACCOUNT: "secret-value",
        }
        seen = {}

        def secret_reader(account, required=True):
            return secrets.get(account)

        def requester(method, path, **kwargs):
            seen.update({"method": method, "path": path, **kwargs})
            return {"access_token": "access-value"}

        token = hubspot.resolve_access_token(
            secret_reader=secret_reader, requester=requester
        )
        self.assertEqual(token, "access-value")
        self.assertEqual(seen["path"], "/oauth/v1/token")
        self.assertEqual(seen["form"]["grant_type"], "refresh_token")

    def test_oauth_mode_skips_pat(self):
        secrets = {
            hubspot.PAT_ACCOUNT: "pat-na1-value",
            hubspot.REFRESH_TOKEN_ACCOUNT: "refresh-value",
            hubspot.CLIENT_ID_ACCOUNT: "client-value",
            hubspot.CLIENT_SECRET_ACCOUNT: "secret-value",
        }

        def secret_reader(account, required=True):
            return secrets.get(account)

        def requester(method, path, **kwargs):
            return {"access_token": "oauth-access"}

        token = hubspot.resolve_access_token(
            secret_reader=secret_reader, requester=requester, auth_mode="oauth"
        )
        self.assertEqual(token, "oauth-access")

    def test_no_credentials_fails_closed(self):
        def secret_reader(account, required=True):
            if required:
                raise hubspot.HubSpotTranscriptError(f"Missing '{account}'")
            return None

        with self.assertRaises(hubspot.HubSpotTranscriptError):
            hubspot.resolve_access_token(
                secret_reader=secret_reader, requester=lambda *a, **k: {}
            )


class RetrievalTests(unittest.TestCase):
    def test_retrieve_call_transcript_follows_transcription_id(self):
        paths = []

        def requester(method, path, token=None, **_kwargs):
            paths.append(path)
            if path.startswith("/crm/v3/objects/calls/"):
                return {
                    "id": "42",
                    "properties": {
                        "hs_call_transcription_id": "tx-9",
                        "hs_call_has_transcript": "true",
                    },
                }
            return {
                "id": "tx-9",
                "engagementId": 42,
                "transcriptSource": "HUBSPOT_GENERATED",
                "transcriptUtterances": [
                    {
                        "id": "u1",
                        "startTimeMillis": 10,
                        "endTimeMillis": 20,
                        "text": "Hello",
                        "speaker": {"id": "s1", "name": "Speaker"},
                    }
                ],
            }

        result = hubspot.retrieve_call_transcript("42", "token", requester=requester)
        self.assertEqual(result["transcript_id"], "tx-9")
        self.assertEqual(result["utterance_count"], 1)
        self.assertEqual(result["utterances"][0]["text"], "Hello")
        self.assertEqual(
            paths[1], "/crm/extensions/calling/2026-03/transcripts/tx-9"
        )

    def test_missing_transcription_id_fails_closed(self):
        with self.assertRaises(hubspot.HubSpotTranscriptError):
            hubspot.transcription_id_from_call(
                {"properties": {"hs_call_has_transcript": "true"}}
            )


class ErrorPathTests(unittest.TestCase):
    def test_403_missing_scope_surfaces_remediation(self):
        body = json.dumps(
            {
                "status": "error",
                "category": "MISSING_SCOPES",
                "message": "This app hasn't been granted all required scopes",
            }
        ).encode()
        with self.assertRaises(hubspot.HubSpotTranscriptError) as ctx:
            hubspot._request_json(
                "GET",
                "/crm/extensions/calling/2026-03/transcripts/tx-9",
                token="token",
                opener=_http_error_opener(403, body),
            )
        message = str(ctx.exception)
        self.assertIn("403", message)
        self.assertIn("MISSING_SCOPES", message)
        self.assertIn("crm.extensions_calling_transcripts.read", message)

    def test_404_no_transcript_is_explained(self):
        body = json.dumps({"status": "error", "category": "OBJECT_NOT_FOUND"}).encode()
        with self.assertRaises(hubspot.HubSpotTranscriptError) as ctx:
            hubspot._request_json(
                "GET",
                "/crm/extensions/calling/2026-03/transcripts/tx-9",
                token="token",
                opener=_http_error_opener(404, body),
            )
        message = str(ctx.exception)
        self.assertIn("404", message)
        self.assertIn("not found", message.lower())

    def test_401_expired_token_is_explained(self):
        body = json.dumps({"status": "error", "category": "INVALID_AUTHENTICATION"}).encode()
        with self.assertRaises(hubspot.HubSpotTranscriptError) as ctx:
            hubspot._request_json(
                "GET",
                "/crm/v3/objects/calls/42",
                token="expired",
                opener=_http_error_opener(401, body),
            )
        message = str(ctx.exception)
        self.assertIn("401", message)
        self.assertIn("expired", message.lower())

    def test_no_secret_leaks_into_error_messages(self):
        body = b'{"category": "INVALID_AUTHENTICATION"}'
        with self.assertRaises(hubspot.HubSpotTranscriptError) as ctx:
            hubspot._request_json(
                "GET",
                "/crm/v3/objects/calls/42",
                token="pat-na1-supersecretvalue",
                opener=_http_error_opener(401, body),
            )
        self.assertNotIn("supersecret", str(ctx.exception))


class CliTests(unittest.TestCase):
    def test_cli_verification_rejects_empty_transcript(self):
        original_token = hubspot.resolve_access_token
        original_retrieve = hubspot.retrieve_call_transcript
        hubspot.resolve_access_token = lambda: "token"
        hubspot.retrieve_call_transcript = lambda call_id, token: {
            "ok": True,
            "call_id": call_id,
            "transcript_source": "HUBSPOT_GENERATED",
            "engagement_id": int(call_id),
            "utterance_count": 0,
        }
        try:
            self.assertEqual(hubspot.main(["verify", "--call-id", "42"]), 1)
        finally:
            hubspot.resolve_access_token = original_token
            hubspot.retrieve_call_transcript = original_retrieve

    def test_cli_verification_rejects_engagement_mismatch(self):
        original_token = hubspot.resolve_access_token
        original_retrieve = hubspot.retrieve_call_transcript
        hubspot.resolve_access_token = lambda: "token"
        hubspot.retrieve_call_transcript = lambda call_id, token: {
            "ok": True,
            "call_id": call_id,
            "transcript_source": "HUBSPOT_GENERATED",
            "engagement_id": 999,
            "utterance_count": 3,
        }
        try:
            self.assertEqual(hubspot.main(["verify", "--call-id", "42"]), 1)
        finally:
            hubspot.resolve_access_token = original_token
            hubspot.retrieve_call_transcript = original_retrieve


if __name__ == "__main__":
    unittest.main()
