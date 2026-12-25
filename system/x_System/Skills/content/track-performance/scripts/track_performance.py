#!/usr/bin/env python3
"""Collect content performance without inventing unavailable metrics."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import importlib.util
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse, parse_qs

ROOT = Path(__file__).resolve().parents[5]
CONTENT = ROOT / "x_System" / "Assistant" / "content"
MASTER = CONTENT / "_master.md"
SNAPSHOTS = CONTENT / "_performance_snapshots.jsonl"
SUMMARY = CONTENT / "_performance_summary.md"
STATE = CONTENT / "_performance_state.json"
BUSINESS_OUTCOMES = CONTENT / "_business_outcomes.jsonl"
X_FETCH = ROOT / "x_System" / "Skills" / "utilities" / "api" / "x-api" / "scripts" / "fetch_x.py"
YT_HELPER = ROOT / "x_System" / "Skills" / "marketing" / "channels" / "youtube" / "api" / "scripts" / "yt_thumbnail_ops.py"
PAGE_METRICS = ROOT / "x_System" / "Skills" / "utilities" / "api" / "google-search-performance" / "scripts" / "fetch_page_metrics.py"
TOOLS = ROOT / "x_System" / "Skills" / "content" / "scripts" / "content_markdown_tools.py"

IDEA_RE = re.compile(r"^- \[[ xX]\] (?P<id>(?:IDEA|CI)-[^|]+?) \|")
FIELD_RE = re.compile(r"\|\s*([a-zA-Z0-9_-]+):([^|]+)")


def fields(line: str) -> dict[str, str]:
    return {m.group(1): m.group(2).strip() for m in FIELD_RE.finditer(line)}


def set_field(line: str, key: str, value: object) -> str:
    value = str(value)
    pattern = re.compile(rf"(\|\s*{re.escape(key)}:)[^|]+")
    if pattern.search(line):
        return pattern.sub(rf"\g<1>{value} ", line)
    return f"{line} | {key}:{value}"


def platform_for(url: str) -> str:
    if re.search(r"(?:x|twitter)\.com/", url):
        return "x"
    if "linkedin.com/" in url:
        return "linkedin"
    if re.search(r"(?:youtube\.com|youtu\.be)/", url):
        return "youtube"
    if "blog.example/" in url:
        return "owner-blog"
    if "company.example/" in url:
        return "yourcompany"
    if "facebook.com/" in url:
        return "facebook"
    if "instagram.com/" in url:
        return "instagram"
    if "tiktok.com/" in url:
        return "tiktok"
    return "other"


def load_published(master: Path) -> list[dict]:
    out = []
    for idx, line in enumerate(master.read_text().splitlines()):
        match = IDEA_RE.match(line)
        if not match:
            continue
        record_fields = fields(line)
        if record_fields.get("status") != "published":
            continue
        targets = []
        for key, value in record_fields.items():
            if key == "url" or key.startswith("url_"):
                if value.startswith("https://"):
                    targets.append((key, value))
        if not targets:
            continue
        out.append({"line_index": idx, "line": line, "id": match.group("id").strip(), "fields": record_fields, "targets": targets})
    return out


def fetch_x(url: str) -> dict:
    proc = subprocess.run(
        [sys.executable, str(X_FETCH), "--url", url, "--raw"],
        cwd=ROOT, capture_output=True, text=True, timeout=45,
    )
    if proc.returncode:
        raise RuntimeError((proc.stderr or proc.stdout).strip()[:500])
    data = json.loads(proc.stdout)
    metrics = data.get("metrics") or {}
    return {
        "impressions": metrics.get("impression_count"),
        "reactions": metrics.get("like_count"),
        "comments": metrics.get("reply_count"),
        "reposts": (metrics.get("retweet_count") or 0) + (metrics.get("quote_count") or 0),
        "saves": metrics.get("bookmark_count"),
    }


def youtube_video_id(url: str) -> str:
    parsed = urlparse(url)
    if parsed.netloc in {"youtu.be", "www.youtu.be"}:
        return parsed.path.strip("/").split("/")[0]
    if parsed.path == "/watch":
        return (parse_qs(parsed.query).get("v") or [""])[0]
    match = re.search(r"/(?:shorts|live|embed)/([^/?]+)", parsed.path)
    return match.group(1) if match else ""


def fetch_youtube(url: str) -> dict:
    video_id = youtube_video_id(url)
    if not video_id:
        raise RuntimeError("could not parse YouTube video id")
    spec = importlib.util.spec_from_file_location("yt_thumbnail_ops", YT_HELPER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    last_error = None
    for label, secret in (("YourCompany", "youtube-refresh-token-yourcompany"), ("site-b", "youtube-refresh-token-site-b")):
        try:
            token = module.access_token(secret)
            response = module.requests.get(
                f"{module.API}/videos", params={"part": "snippet,statistics", "id": video_id},
                headers=module._h(token), timeout=30,
            )
            response.raise_for_status()
            items = response.json().get("items", [])
            if not items:
                continue
            stats = items[0].get("statistics", {})
            return {
                "views": int(stats["viewCount"]) if "viewCount" in stats else None,
                "reactions": int(stats["likeCount"]) if "likeCount" in stats else None,
                "comments": int(stats["commentCount"]) if "commentCount" in stats else None,
                "reposts": None, "saves": None, "account": label,
            }
        except Exception as exc:
            last_error = exc
    raise RuntimeError(f"video unavailable through configured company YouTube tokens: {last_error or 'not found'}")


def fetch_yourcompany(url: str, checkpoint: str) -> dict:
    days = {"24h": 1, "7d": 7, "30d": 30, "90d+": 90}[checkpoint]
    proc = subprocess.run([sys.executable, str(PAGE_METRICS), "--url", url, "--windows", str(days)],
                          cwd=ROOT, capture_output=True, text=True, timeout=90)
    if proc.returncode:
        raise RuntimeError((proc.stderr or proc.stdout).strip()[:500])
    data = json.loads(proc.stdout)
    if data.get("errors"):
        raise RuntimeError("; ".join(str(x) for x in data["errors"])[:500])
    window = data.get("windows", {}).get(f"days_{days}", {})
    ga = window.get("ga4", {}).get("current", {})
    gsc = window.get("gsc", {}).get("current", {})
    return {"impressions": int(gsc.get("impressions", 0)), "reactions": None, "comments": None,
            "reposts": None, "saves": None, "search_clicks": int(gsc.get("clicks", 0)),
            "web_sessions": int(ga.get("sessions", 0)), "pageviews": int(ga.get("pageviews", 0)),
            "index_status": data.get("index_status")}


def checkpoint_for(age_days: int, mode: str) -> str | None:
    if age_days < 1:
        return None
    if age_days <= 2:
        return "24h"
    if age_days <= 9:
        return "7d"
    if age_days <= 35:
        return "30d"
    if mode == "backfill":
        return "90d+"
    return None


def engagement_rate(metrics: dict) -> float | None:
    reach = primary_reach(metrics)
    if not isinstance(reach, int) or reach <= 0:
        return None
    actions = sum(
        value for key, value in metrics.items()
        if key in {"reactions", "comments", "reposts", "saves"} and isinstance(value, int)
    )
    return round(actions / reach, 6)


def primary_reach(metrics: dict) -> int | None:
    """Return the platform's honest primary reach measure without relabeling it."""
    for key in ("impressions", "views", "pageviews"):
        value = metrics.get(key)
        if isinstance(value, int):
            return value
    return None


def reach_label(metrics: dict) -> str:
    for key in ("impressions", "views", "pageviews"):
        if isinstance(metrics.get(key), int):
            return key
    return "reach"


def load_snapshots(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def load_business_outcomes(path: Path = BUSINESS_OUTCOMES) -> list[dict]:
    return load_snapshots(path)


def latest_by_idea(snapshots: list[dict]) -> list[dict]:
    latest = {}
    migrated = {(item.get("idea_id"), item.get("platform")) for item in snapshots if item.get("checkpoint")}
    for snapshot in snapshots:
        if snapshot.get("status") == "complete":
            if not snapshot.get("checkpoint") and (snapshot.get("idea_id"), snapshot.get("platform")) in migrated:
                continue
            latest[snapshot.get("record_key", f"{snapshot['idea_id']}:{snapshot.get('platform', 'other')}")] = snapshot
    return list(latest.values())


def latest_any_by_idea(snapshots: list[dict]) -> dict[str, dict]:
    latest = {}
    for snapshot in snapshots:
        latest[snapshot.get("record_key", f"{snapshot['idea_id']}:{snapshot.get('platform', 'other')}")] = snapshot
    return latest


def percentile_labels(latest: list[dict]) -> dict[str, str]:
    result = {}
    groups = defaultdict(list)
    for snapshot in latest:
        if isinstance(primary_reach(snapshot), int):
            groups[(snapshot["platform"], snapshot.get("checkpoint", "legacy"), snapshot.get("format", "unknown"))].append(snapshot)
    for items in groups.values():
        if len(items) < 3:
            for item in items:
                result[item.get("record_key", item["idea_id"])] = "insufficient-sample"
            continue
        ordered = sorted(items, key=lambda item: (primary_reach(item) or 0, item.get("engagement_rate") or 0))
        for rank, item in enumerate(ordered):
            percentile = rank / max(1, len(ordered) - 1)
            label = "bottom-10" if percentile <= .1 else "bottom-25" if percentile <= .25 else "median" if percentile < .75 else "top-25" if percentile < .9 else "top-10"
            result[item.get("record_key", item["idea_id"])] = label
    return result


def weekly_learning(path: Path) -> str:
    if not path.exists():
        return ""
    text = path.read_text()
    marker = "## Weekly Learning"
    if marker not in text:
        return ""
    return text[text.index(marker):].strip()


def render_summary(snapshots: list[dict], state: dict, preserved_weekly: str = "", outcomes: list[dict] | None = None) -> str:
    latest = latest_by_idea(snapshots)
    labels = percentile_labels(latest)
    measurable = sorted(latest, key=lambda item: (primary_reach(item) if primary_reach(item) is not None else -1), reverse=True)
    lines = [
        "# Content Performance Summary", "", f"Generated: {state.get('last_run_at', 'never')}", "",
        "## Coverage", "", f"- Published records discovered: {state.get('published_records', 0)}",
        f"- Measurable records: {len(latest)}", f"- Unavailable records this run: {state.get('unavailable_records', 0)}",
        f"- Failed records this run: {state.get('failed_records', 0)}", "", "## Platform Health", "",
    ]
    for platform, health in sorted((state.get("platforms") or {}).items()):
        lines.append(f"- {platform}: {health}")
    lines += ["", "## Measured Posts", ""]
    if not measurable:
        lines.append("No measurable published posts yet.")
    for item in measurable:
        rate = item.get("engagement_rate")
        rate_text = f"{rate * 100:.2f}%" if isinstance(rate, (int, float)) else "unavailable"
        reach = primary_reach(item)
        label = reach_label(item)
        lines.append(
            f"- {item['idea_id']} [{item['platform']}] {reach if reach is not None else 'unavailable'} {label}, "
            f"{item.get('saves', 'unavailable')} saves, {item.get('comments', 'unavailable')} comments, "
            f"{rate_text} engagement, checkpoint {item.get('checkpoint', 'legacy')}, "
            f"age {item.get('measurement_age_days', 'unknown')} days, "
            f"{labels.get(item.get('record_key', item['idea_id']), 'insufficient-sample')}"
        )
    outcomes = outcomes or []
    lines += ["", "## Verified Business Outcomes", ""]
    if not outcomes:
        lines.append("No verified HubSpot or Attio business outcomes are attributed yet.")
    else:
        counts = defaultdict(int)
        for outcome in outcomes:
            counts[outcome.get("outcome_type", "unknown")] += 1
        for kind, count in sorted(counts.items()):
            lines.append(f"- {kind}: {count}")
    lines += [
        "", "## Interpretation Rules", "", "- Compare only within the same platform.",
        "- Fewer than three measurable posts is insufficient for ranking.",
        "- Unavailable metrics are unknown, never zero.",
        "- Business outcomes remain separate from platform engagement.", "",
    ]
    if preserved_weekly:
        lines += [preserved_weekly, ""]
    return "\n".join(lines)


def collect(mode: str, master: Path = MASTER, snapshots_path: Path = SNAPSHOTS, summary_path: Path = SUMMARY, state_path: Path = STATE) -> int:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    today = now.date().isoformat()
    records = load_published(master)
    lines = master.read_text().splitlines()
    snapshots = load_snapshots(snapshots_path)
    existing = {(item.get("record_key"), item.get("checkpoint")) for item in snapshots}
    counts = defaultdict(int)
    platforms = {}
    new_snapshots = []
    for record in records:
        record_fields = record["fields"]
        published = record_fields.get("published")
        try:
            age_days = (now.date() - datetime.fromisoformat(published).date()).days if published else 0
        except ValueError:
            age_days = 0
        checkpoint = checkpoint_for(age_days, mode)
        if checkpoint is None:
            counts["not_due"] += 1
            continue
        for url_field, url in record["targets"]:
            platform = platform_for(url)
            record_key = f"{record['id']}:{platform}:{url}"
            if (record_key, checkpoint) in existing:
                counts["deduplicated"] += 1
                continue
            snapshot = {
                "idea_id": record["id"], "record_key": record_key, "platform": platform,
                "url_field": url_field, "url": url, "snapshot_at": now.isoformat().replace("+00:00", "Z"),
                "snapshot_date": today, "checkpoint": checkpoint, "measurement_age_days": age_days,
                "format": record_fields.get("format", "unknown"),
            }
            try:
                if platform == "x":
                    snapshot.update(fetch_x(url))
                    snapshot["engagement_rate"] = engagement_rate(snapshot)
                    snapshot.update(status="complete", source="official-x-api")
                    platforms[platform] = "available"
                elif platform == "linkedin":
                    snapshot.update(status="unavailable", source="none", reason="No sanctioned LinkedIn engagement analytics read path is configured. Blotato is publish-only.")
                    platforms[platform] = "unavailable"
                elif platform == "youtube":
                    snapshot.update(fetch_youtube(url))
                    snapshot["engagement_rate"] = engagement_rate(snapshot)
                    snapshot.update(status="complete", source="youtube-data-api-v3")
                    platforms[platform] = "available-public-statistics"
                elif platform == "yourcompany":
                    snapshot.update(fetch_yourcompany(url, checkpoint))
                    snapshot.update(status="complete", source="ga4-gsc-page-metrics")
                    platforms[platform] = "available"
                elif platform == "owner-blog":
                    snapshot.update(status="unavailable", source="none", reason="Website analytics adapter is not configured.")
                    platforms[platform] = "unavailable"
                elif platform in {"facebook", "instagram", "tiktok"}:
                    snapshot.update(status="unavailable", source="none", reason=f"{platform} analytics adapter is not configured.")
                    platforms[platform] = "unavailable"
                else:
                    snapshot.update(status="unavailable", source="none", reason="Unsupported platform URL.")
                    platforms[platform] = "unavailable"
            except Exception as exc:
                snapshot.update(status="failed", source="collector", reason=str(exc)[:500])
                platforms[platform] = "failed"
            new_snapshots.append(snapshot)
            counts[snapshot["status"]] += 1

    if new_snapshots:
        snapshots_path.parent.mkdir(parents=True, exist_ok=True)
        with snapshots_path.open("a") as handle:
            for snapshot in new_snapshots:
                handle.write(json.dumps(snapshot, sort_keys=True) + "\n")
        snapshots.extend(new_snapshots)

    todays_snapshots = [item for item in snapshots if item.get("snapshot_date") == today]
    for item in todays_snapshots:
        if item.get("platform"):
            platforms[item["platform"]] = "available" if item.get("status") == "complete" else item.get("status", "unknown")
    latest = latest_by_idea(snapshots)
    labels = percentile_labels(latest)
    latest_map = latest_any_by_idea(snapshots)
    for record in records:
        line = lines[record["line_index"]]
        for url_field, url in record["targets"]:
            platform = platform_for(url)
            record_key = f"{record['id']}:{platform}:{url}"
            snapshot = latest_map.get(record_key)
            if not snapshot:
                continue
            prefix = "" if url_field == "url" else f"{platform}_"
            line = set_field(line, f"{prefix}performance_status", snapshot["status"])
            line = set_field(line, f"{prefix}performance_checked", snapshot["snapshot_date"])
            for key in ["impressions", "views", "pageviews", "web_sessions", "search_clicks", "reactions", "comments", "reposts", "saves"]:
                if isinstance(snapshot.get(key), int):
                    line = set_field(line, f"{prefix}{key}", snapshot[key])
            if isinstance(snapshot.get("engagement_rate"), (int, float)):
                line = set_field(line, f"{prefix}engagement_rate", snapshot["engagement_rate"])
            if snapshot.get("status") == "complete":
                line = set_field(line, f"{prefix}performance_percentile", labels.get(record_key, "insufficient-sample"))
        lines[record["line_index"]] = line
    master.write_text("\n".join(line.rstrip() for line in lines) + "\n")

    state = {
        "schema_version": 1, "last_run_at": now.isoformat().replace("+00:00", "Z"), "mode": mode,
        "published_records": len(records), "measurable_records": len(latest),
        "unavailable_records": sum(1 for item in todays_snapshots if item.get("status") == "unavailable"),
        "failed_records": sum(1 for item in todays_snapshots if item.get("status") == "failed"),
        "new_snapshots": len(new_snapshots), "counts": dict(counts), "platforms": platforms,
    }
    state_path.write_text(json.dumps(state, indent=2) + "\n")
    summary_path.write_text(render_summary(snapshots, state, weekly_learning(summary_path), load_business_outcomes()))
    subprocess.run([sys.executable, str(TOOLS), "fix-state"], cwd=ROOT, check=True, capture_output=True, text=True)
    check = subprocess.run([sys.executable, str(TOOLS), "validate"], cwd=ROOT, capture_output=True, text=True)
    if check.returncode:
        print(check.stdout)
        return check.returncode
    print(json.dumps(state, indent=2))
    return 0


def offline_test() -> int:
    with tempfile.TemporaryDirectory() as directory:
        master = Path(directory) / "master.md"
        master.write_text("# T\n\n## Published\n- [x] IDEA-2026-01-01-001 | A | property:[owner] | type:written | format:thread | channel:twitter | pillar:Test pillar | source:test | hook:h | status:published | published:2026-01-01 | url:https://x.com/owner/status/1\n")
        assert len(load_published(master)) == 1
        assert platform_for("https://linkedin.com/posts/a") == "linkedin"
        assert fields(set_field("- [x] X | status:published", "impressions", 10))["impressions"] == "10"
        assert engagement_rate({"impressions": 100, "reactions": 2, "comments": 1, "reposts": 0, "saves": 1}) == .04
        assert engagement_rate({"views": 100, "reactions": 2, "comments": 1}) == .03
        assert primary_reach({"views": 42}) == 42
        samples = [{"idea_id": str(i), "platform": "x", "status": "complete", "impressions": i, "engagement_rate": .1} for i in range(1, 6)]
        labels = percentile_labels(samples)
        assert labels["5"] == "top-10" and labels["1"] == "bottom-10"
    print("offline tests: PASS")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["collect", "backfill", "summary", "test"])
    args = parser.parse_args()
    if args.command == "test":
        return offline_test()
    if args.command == "summary":
        state = json.loads(STATE.read_text()) if STATE.exists() else {"last_run_at": "never"}
        SUMMARY.write_text(render_summary(load_snapshots(SNAPSHOTS), state, weekly_learning(SUMMARY), load_business_outcomes()))
        print(SUMMARY)
        return 0
    return collect("backfill" if args.command == "backfill" else "collect")


if __name__ == "__main__":
    raise SystemExit(main())
