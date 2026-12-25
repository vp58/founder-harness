"""Four checks look for keys: the sync, the file scanner, the output guard and the gate on connected tools. A format one of them
knows and another misses is a hole, so every format is tried on all four. Add a sample here when you add a format."""
import importlib.util
import sys
import unittest
from pathlib import Path

from founder_harness import network as net

SCRIPTS = Path(__file__).resolve().parents[1] / "system/x_System/Scripts"


def load(name):
    sys.path.insert(0, str(SCRIPTS))
    try:
        spec = importlib.util.spec_from_file_location("kl_" + name.replace("-", "_"), SCRIPTS / f"{name}.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(SCRIPTS))


def mix(n):      # letters and numbers without a meaning
    return ("aB3xK9mQ2wE7rT5yU8pL4sD6" * 20)[:n]


def low(n):
    return ("3f9a1c7e5b2d8046" * 10)[:n]


# Made up, and in two pieces, so no scanner takes this file for a leak.
SAMPLES = {
    "Ably": mix(6) + "." + mix(6) + ":" + mix(43), "sign-in token": "ey" + "J" + mix(20) + ".ey" + "J" + mix(20) + "." + mix(43),
    "Stripe live": "sk" + "_live_" + mix(24), "Stripe test": "rk" + "_test_" + mix(24), "Stripe webhook": "whs" + "ec_" + mix(32),
    "Slack bot": "xox" + "b-" + mix(40), "Slack legacy": "xox" + "o-" + mix(40), "Slack export": "xox" + "e-" + mix(40), "Slack session": "xox" + "c-" + mix(40), "Slack app": "xa" + "pp-1-" + mix(40),
    "GitHub": "gh" + "p_" + mix(36), "GitHub fine": "github" + "_pat_" + mix(60), "AWS": "AK" + "IA" + "ABCDEFGH23456789", "Google": "AI" + "za" + mix(35), "Google access": "ya" + "29." + mix(120), "Google secret": "GOC" + "SPX-" + mix(28), "Google refresh": "1/" + "/0" + mix(50),
    "Anthropic": "sk" + "-ant-" + mix(60), "OpenAI": "sk" + "-proj-" + mix(60), "OpenRouter": "sk" + "-or-" + mix(60), "Hugging Face": "h" + "f_" + mix(34), "xAI": "x" + "ai-" + mix(80), "Azure": "A" * 52 + "JQQ" + "J9" + "9B0C1D2E",
    "SendGrid": "S" + "G." + mix(22) + "." + mix(43), "Twilio": "S" + "K" + low(32), "HubSpot": "pa" + "t-na1-" + low(8) + "-" + "-".join([low(4)] * 3) + "-" + low(12), "Linear": "lin" + "_api_" + mix(40),
    "Notion": "nt" + "n_" + mix(46), "Notion older": "sec" + "ret_" + mix(43), "GitLab": "gl" + "pat-" + mix(24), "npm": "np" + "m_" + mix(36), "PyPI": "py" + "pi-" + mix(80), "DigitalOcean": "do" + "p_v1_" + low(64), "Shopify": "shp" + "at_" + low(32),
    "Atlassian": "AT" + "ATT3" + mix(80), "Mailgun": "ke" + "y-" + low(32), "Figma": "fi" + "gd_" + mix(40), "Sentry": "snt" + "ryu_" + mix(64), "Render": "rn" + "d_" + mix(28), "Resend": "r" + "e_" + mix(8) + "_" + mix(24), "Docker": "dc" + "kr_pat_" + mix(27),
    "Meta": "EA" + "A" + mix(150), "Supabase": "sb" + "p_" + low(40), "Contentful": "CF" + "PAT-" + mix(43), "Postman": "PM" + "AK-" + mix(59), "Airtable": "pa" + "t" + mix(14) + "." + low(64), "Telegram": "123456789" + ":A" + "A" + mix(33), "age": "AGE-SECRET" + "-KEY-1" + "QPZRY9X8GF2TVDW0S3JN" * 3,
    "short login header": "Authorization" + ": Bearer " + mix(24), "PGP": "-----BEGIN PGP PRIVATE " + "KEY BLOCK-----\n" + mix(400) + "\n-----END PGP PRIVATE " + "KEY BLOCK-----", "SSH": "-----BEGIN OPENSSH PRIVATE " + "KEY-----\n" + mix(400) + "\n-----END OPENSSH PRIVATE " + "KEY-----",
    "database login in letters": "mysql" + "://app:Winter" + "Sunshine@db.example.org/main", "mail server login": "smtps" + "://app:Winter" + "Sunshine@mail.example.org",
    "database login": "postgres" + "://app:" + mix(16) + "@db.example.com/main", "web login": "https" + "://app:" + mix(16) + "@files.example.com/a", "login header": "Authorization" + ": Bearer " + mix(40),
}
FINE = ["re_training_materials_for_the_new_team", "secret_santa_list_for_december", "key-results-for-the-third-quarter-of-2026", "https://example.com/a?b=c", "The keynote is on 12 May at 10:00", "task-list-for-the-clinic-in-dublin-2026"]


class KeyLists(unittest.TestCase):
    def test_every_check_knows_every_format(self):
        scan, guard, gate = load("secret_scan"), load("secret_output_guard"), load("connected-tool-gate")
        shapes = [r for _, sort, r in scan.RULES if sort == "key"]
        for name, key in SAMPLES.items():
            text = f"the login is {key} for now"
            self.assertTrue(net.KEYS.search(text.encode()), f"sync misses {name}")
            self.assertTrue(any(r.search(text) for r in shapes), f"the file scanner misses {name}")
            self.assertNotIn(key, guard.mask(text, b"salt", {}), f"the output guard misses {name}")
            self.assertTrue(gate.holds_key({"content": text}), f"the gate on connected tools misses {name}")

    def test_ordinary_words_are_no_keys(self):
        for text in FINE:
            self.assertIsNone(net.KEYS.search(text.encode()), text)
