"""The line-by-line vault scan is kept ONLY as the reference for
test_vault_scan_fast.py. Line-by-line scans can be slow on large vaults.
500,000 lines), which hung card staging. Never import this from production code.

The test executes this source inside prior_context_check's own namespace, so every name it
uses (CONV_DIR, STOPWORDS, _turn_header, is_own_draft_note ...) is the live one.
"""
# flake8: noqa
def vault_context_old(terms: list[str], rounds: int = VAULT_ROUNDS, draft: str = "",
                  weak: list[str] | None = None,
                  anchors: list[str] | None = None) -> tuple[list[str], list[dict]]:
    """Multi-round sweep of Owner's own record: every Discord conversation transcript
    (his words there are authoritative: "already sent", "closed", "done"), MEMORY.md
    suppressions and active task files. A snippet counts only when it matches two or
    more distinct terms. Each round adds proper nouns found in the best snippets, until
    a round finds nothing new. Returns (snippet lines, search log)."""
    files: list[Path] = []
    for d, pat in ((CONV_DIR, "*.md"), (TASK_DIR, "*.md"), (DONE_TASK_DIR, "*.md")):
        if d.exists():
            files += sorted(d.glob(pat))
    # Recent daily logs: the CFO, task and triage jobs record payments and closures there
    # (a payment record lived only there and in a completed task).
    if DAILY_DIR.exists():
        files += sorted(DAILY_DIR.glob("20??-??-??.md"))[-DAILY_LOOKBACK_DAYS:]
    if MEMORY_MD.exists():
        files.append(MEMORY_MD)
    corpus = []
    for f in files:
        try:
            text = f.read_text(errors="ignore")
        except Exception:  # noqa: BLE001
            continue
        corpus.append((f, text.splitlines()))
    weak_l = {t.lower() for t in (weak or [])}
    seen_terms = {t.lower() for t in terms} | weak_l
    original = {t.lower() for t in terms} - weak_l
    active = list(dict.fromkeys(list(terms) + list(weak or [])))
    found: dict[tuple, tuple] = {}
    log: list[dict] = []
    for rnd in range(1, rounds + 1):
        low_terms = [t.lower() for t in active]
        # Short terms (IRS, ABC, XYZ) match whole words only, so "ato" never hits "automation".
        short = {t: re.compile(rf"\b{re.escape(t)}\b") for t in low_terms if len(t) <= 4}

        def _hits(text: str) -> set[str]:
            return {t for t in low_terms if (short[t].search(text) if t in short else t in text)}

        new_hits = 0
        for f, lines in corpus:
            for i, line in enumerate(lines):
                ll = line.lower()
                matched = _hits(ll)
                if not matched:
                    continue
                window = " ".join(lines[max(0, i - 1): i + 2]).lower()
                matched |= _hits(window)
                orig = matched & original
                if len(orig) < 2 and not (orig and len(matched) >= 3):
                    continue
                if weak_l and not orig:
                    continue
                score = 2 * len(orig) + min(3, 0.5 * len(matched - original))
                is_owner = _turn_header(lines, i).lower().endswith("user")
                key = (str(f), i // 3)
                prev = found.get(key)
                if prev is None:
                    new_hits += 1
                if prev is None or score > prev[0]:
                    found[key] = (score, f, i, line, sorted(matched), is_owner)
        log.append({"round": rnd, "terms": active, "new_snippets": new_hits})
        best = sorted(found.values(), key=lambda x: -x[0])[:10]
        nxt = []
        for _, _, _, line, _, _ in best:
            for m in re.findall(r"\b[A-Z][a-zA-Z&'-]{3,}\b", line):
                if m.lower() not in seen_terms and m.lower() not in STOPWORDS:
                    seen_terms.add(m.lower())
                    nxt.append(m)
        if not nxt or new_hits == 0:
            break
        active = active + nxt[:8]
    def _mtime(path):
        # A vault file can be moved or completed by another job mid-sweep; never crash on it.
        try:
            return path.stat().st_mtime
        except OSError:
            return 0.0
    order = sorted(found.values(), key=lambda x: (-x[0], -_mtime(x[1])))
    if draft:
        dsh = _shingles(draft)
        kept, dropped = [], 0
        for x in order:
            _, f, i, _, _, is_owner = x
            lines = next(ls for ff, ls in corpus if ff == f)
            snip = " ".join(l.strip() for l in lines[max(0, i - 1): i + 2] if l.strip())
            if not is_owner and is_own_draft_note(snip, _turn_header(lines, i), dsh):
                dropped += 1
                continue
            kept.append(x)
        order = kept
        log.append({"own_draft_notes_excluded": dropped})
    # Owner's own words get reserved slots: "already sent" from them outranks any bot summary.
    # The owner's newest words about THIS person win the reserved slots.
    # Exclude duplicate, unrelated lines that match only
    # signature words ("dash", "yourcompany"), so the judge never saw their instruction to
    # "double confirm and give them the two options" and blocked their own requested email twice.
    # Dedupe by text, then give up to 5 slots to the newest Owner turns in transcripts that name
    # the person, and the rest by score.
    seen_txt: set[str] = set()
    vin_all = []
    for x in order:
        if not x[5]:
            continue
        k = re.sub(r"\s+", " ", x[3].strip().lower())[:200]
        if k in seen_txt:
            continue
        seen_txt.add(k)
        vin_all.append(x)
    anc = [a.lower() for a in (anchors or []) if a and len(a) >= 4]
    lines_of = {str(f): ls for f, ls in corpus}

    def _near_anchor(x) -> bool:
        # The person is named within ANCHOR_WINDOW lines of Owner's words (their turn, or the bot
        # turns around it), so the words are about this person, not just the same file.
        ls = lines_of[str(x[1])]
        near = "\n".join(ls[max(0, x[2] - ANCHOR_WINDOW): x[2] + ANCHOR_WINDOW]).lower()
        return any(a in near for a in anc)

    anchored = [x for x in vin_all if anc and _near_anchor(x)]
    anchored.sort(key=lambda x: (_turn_header(lines_of[str(x[1])], x[2]), x[2]), reverse=True)
    owner = anchored[:5]
    owner += [x for x in vin_all if x not in owner][:8 - len(owner)]
    # Done-evidence slots: a specific anchor next to a done-signal (paid, receipt, closed) is what
    # decides whether a commitment line is still true (a past bill).
    done_l = {d.lower() for d in DONE_SIGNALS}
    done_ev = [x for x in order if x not in owner and (set(x[4]) & done_l) and len(set(x[4]) & original) >= 2][:6]
    rest = [x for x in order if x not in owner and x not in done_ev
            and (not x[5] or x in vin_all)]  # duplicate Owner lines stay out
    ranked = owner + done_ev + rest[:max(0, MAX_VAULT_SNIPPETS - len(owner) - len(done_ev))]
    out = []
    for score, f, i, line, matched, is_owner in ranked:
        lines = next(ls for ff, ls in corpus if ff == f)
        snippet = " ".join(l.strip() for l in lines[max(0, i - 1): i + 2] if l.strip())[:700]
        rel = f.relative_to(VAULT) if str(f).startswith(str(VAULT)) else f
        who = "OWNER SAID" if is_owner else "note"
        out.append(f"[{who} | {rel.name} | {_turn_header(lines, i)} | matched {', '.join(matched)}] {snippet}")
    return out, log
