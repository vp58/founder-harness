"""Work identity boundaries. Classification belongs to the personal intake worker.
These local checks can veto a company label, never promote an unknown task.
"""
import re

WORK_DOMAINS = ('company.example', 'product.example', 'product.example')

def company_identity(email):
    domain = (email or '').strip().lower().rsplit('@', 1)[-1]
    return any(domain == d or domain.endswith('.' + d) for d in WORK_DOMAINS)

PRIVATE = re.compile(
    r"\b(?:personal|mixed scope|private life|family|my wife|my husband|my partner|my child|"
    r"my (?:bank|checking|savings|brokerage|mortgage|tax|taxes|legal|finances|will|credit card|banking|lawyer|attorney|doctor|therapist|health|medical|insurance|medication|prescription)|"
    r"bank account|routing number|account number|social security|SSN|IBAN|passport|"
    r"health records?|medical records?|diagnosis|diagnosed|lab results?|blood test|medications?|"
    r"prenuptial|prenup|divorce|custody|estate planning|last will|immigration|"
    r"wedding|honeymoon|home address|date of birth|owner@gmail\.com)\b"
    r"|(?:\b\d{3}-\d{2}-\d{4}\b|\b\d{9,18}\b)|(?:\d[ -]?){13,19}\b"
    r"|(?:/Users/|x_System/Assistant/(?:daily|conversations|logs)/|Efforts/Personal/|"
    r"Atlas/People/Personal/|BEGIN [A-Z ]*PRIVATE KEY|Bearer\s+\S+|sk-[a-zA-Z0-9_-]{12,})",
    re.I)

def work_only(scope, *parts):
    return (scope == 'company' and any(p and p.strip() for p in parts)
            and all(not PRIVATE.search(p or '') for p in parts))

def thread_scope(scope, path, *parts):
    if scope != 'company':
        return scope
    try:
        with open(path, encoding='utf-8') as stream:
            text = stream.read()
    except (OSError, UnicodeError):
        return 'personal'
    # Skip generated frontmatter (Discord snowflakes and local paths).
    if text.startswith('---\n'):
        text = text.partition('\n---\n')[2]
    return 'company' if text.strip() and work_only(scope, text, *parts) else 'personal'
