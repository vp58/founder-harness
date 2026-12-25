#!/usr/bin/env python3
"""Helpers for the YourCompany page-performance skill."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


DEFAULT_SHEET_ID = "GOOGLE_FILE_ID"
PERF_FIELDS = [
    "perf_last_checked_at",
    "perf_report_path",
    "perf_update_date",
    "perf_index_status",
    "perf_verdict",
    "perf_summary",
    "perf_ga_trend_30d",
    "perf_gsc_trend_30d",
    "perf_rank_trend_30d",
    "perf_winner_queries",
    "perf_loser_queries",
    "perf_next_check_on",
]


@dataclass(frozen=True)
class TargetMatch:
    tab: str
    row_number: int
    row: dict[str, str]


def normalize_slug(value: str) -> str:
    value = (value or "").strip()
    if not value:
        return ""
    if value.startswith("http://") or value.startswith("https://"):
        value = urlparse(value).path or "/"
    if not value.startswith("/"):
        value = "/" + value
    if value != "/" and not value.endswith("/"):
        value += "/"
    return value.lower()


def normalize_url(value: str) -> str:
    value = (value or "").strip()
    if not value:
        return ""
    parsed = urlparse(value if "://" in value else f"https://company.example{normalize_slug(value)}")
    path = parsed.path or "/"
    if path != "/" and not path.endswith("/"):
        path += "/"
    return f"{parsed.scheme or 'https'}://{(parsed.netloc or 'company.example').lower()}{path}"


def row_dict(headers: list[str], values: list[str]) -> dict[str, str]:
    return {header: values[i] if i < len(values) else "" for i, header in enumerate(headers)}


def resolve_targets(rows_by_tab: dict[str, list[list[str]]], targets: list[str]) -> list[TargetMatch]:
    matches: list[TargetMatch] = []
    seen: set[tuple[str, int]] = set()
    for target in targets:
        slug = normalize_slug(target)
        url = normalize_url(target) if target.strip() else ""
        raw = target.strip().lower()
        for tab, rows in rows_by_tab.items():
            headers = rows[0]
            for row_number, values in enumerate(rows[1:], start=2):
                row = row_dict(headers, values)
                slugs = {
                    normalize_slug(row.get("target_slug", "")),
                    normalize_slug(row.get("canonical_url", "")),
                    normalize_slug(row.get("published_url", "")),
                }
                ids = {
                    (row.get("content_key", "") or "").strip().lower(),
                    (row.get("wp_object_id", "") or "").strip().lower(),
                }
                urls = {
                    normalize_url(row.get("canonical_url", "")),
                    normalize_url(row.get("published_url", "")),
                }
                if slug and slug in slugs:
                    key = (tab, row_number)
                elif url and url in urls:
                    key = (tab, row_number)
                elif raw and raw in ids:
                    key = (tab, row_number)
                else:
                    continue
                if key not in seen:
                    seen.add(key)
                    matches.append(TargetMatch(tab=tab, row_number=row_number, row=row))
    return matches


def derive_update_date(row: dict[str, str]) -> str:
    for field in ("refresh_completed_on", "published_date", "scheduled_publish_date", "last_updated"):
        if row.get(field):
            return row[field]
    return ""


def trend_label(delta: float | None, positive_threshold: float = 10.0) -> str:
    if delta is None:
        return "new_or_no_baseline"
    if delta >= positive_threshold:
        return "up"
    if delta <= -positive_threshold:
        return "down"
    return "flat"


def rank_trend_label(position_delta: float | None) -> str:
    if position_delta is None:
        return "unknown"
    if position_delta >= 1.0:
        return "up"
    if position_delta <= -1.0:
        return "down"
    return "flat"


def classify_verdict(google_result: dict[str, Any], ahrefs_summary: dict[str, Any] | None = None) -> str:
    days_30 = google_result.get("windows", {}).get("days_30", {})
    ga_delta = days_30.get("ga4", {}).get("delta_vs_prev_pct", {}).get("sessions")
    gsc_click_delta = days_30.get("gsc", {}).get("delta_vs_prev_pct", {}).get("clicks")
    gsc_impression_delta = days_30.get("gsc", {}).get("delta_vs_prev_pct", {}).get("impressions")
    index_status = google_result.get("index_status", "unknown")
    ahrefs_trend = (ahrefs_summary or {}).get("trend", "unknown")
    if index_status in {"not_indexed", "not_yet_visible_in_gsc"} and ga_delta in (0, None):
        return "needs-investigation"
    if (gsc_impression_delta or 0) >= 25 and (gsc_click_delta or 0) >= 0:
        return "early-positive"
    if (ga_delta or 0) <= -20 and (gsc_click_delta or 0) <= -20:
        return "declining"
    if ahrefs_trend == "down" and (gsc_click_delta or 0) < 0:
        return "watch"
    if ga_delta is None and gsc_click_delta is None:
        return "data-gap"
    return "early-neutral"


def summarize_queries(items: list[dict[str, Any]]) -> str:
    return ", ".join(item["query"] for item in items[:5] if item.get("query"))


def build_sheet_update(
    target: TargetMatch,
    google_result: dict[str, Any],
    report_path: str,
    ahrefs_summary: dict[str, Any] | None = None,
) -> dict[str, str]:
    days_30 = google_result.get("windows", {}).get("days_30", {})
    ga4 = days_30.get("ga4", {})
    gsc = days_30.get("gsc", {})
    winners = google_result.get("query_deltas_30d", {}).get("winners", [])
    losers = google_result.get("query_deltas_30d", {}).get("losers", [])
    verdict = classify_verdict(google_result, ahrefs_summary)
    position_delta = gsc.get("delta_vs_prev_pct", {}).get("position")
    return {
        "gsc_clicks": str(gsc.get("current", {}).get("clicks", 0)),
        "gsc_impressions": str(gsc.get("current", {}).get("impressions", 0)),
        "gsc_ctr": str(gsc.get("current", {}).get("ctr", 0)),
        "gsc_position": str(gsc.get("current", {}).get("position", 0)),
        "ga_sessions": str(ga4.get("current", {}).get("sessions", 0)),
        "last_updated": date.today().isoformat(),
        "perf_last_checked_at": date.today().isoformat(),
        "perf_report_path": report_path,
        "perf_update_date": derive_update_date(target.row),
        "perf_index_status": google_result.get("index_status", "unknown"),
        "perf_verdict": verdict,
        "perf_summary": (
            f"{verdict}; GA30={trend_label(ga4.get('delta_vs_prev_pct', {}).get('sessions'))}; "
            f"GSC30={trend_label(gsc.get('delta_vs_prev_pct', {}).get('clicks'))}; "
            f"Rank30={rank_trend_label(position_delta)}"
        ),
        "perf_ga_trend_30d": trend_label(ga4.get("delta_vs_prev_pct", {}).get("sessions")),
        "perf_gsc_trend_30d": trend_label(gsc.get("delta_vs_prev_pct", {}).get("clicks")),
        "perf_rank_trend_30d": rank_trend_label(position_delta),
        "perf_winner_queries": summarize_queries(winners),
        "perf_loser_queries": summarize_queries(losers),
        "perf_next_check_on": (date.today() + timedelta(days=7)).isoformat(),
    }


def build_run_report(results: list[dict[str, Any]]) -> str:
    lines = ["# YourCompany Page Performance", "", f"Generated: {date.today().isoformat()}", ""]
    for item in results:
        target = item["target"]
        google_result = item["google_result"]
        update = item["sheet_update"]
        lines.extend(
            [
                f"## {target['row'].get('title') or target['row'].get('content_key')}",
                "",
                f"- Tab: `{target['tab']}`",
                f"- URL: {google_result['url']}",
                f"- Update date: `{update['perf_update_date'] or 'unknown'}`",
                f"- Index status: `{update['perf_index_status']}`",
                f"- Verdict: `{update['perf_verdict']}`",
                f"- Summary: {update['perf_summary']}",
                "",
                "### Google",
                "",
                f"- GA4 sessions, last 30d: `{update['ga_sessions']}`",
                f"- GSC clicks / impressions / position, last 30d: `{update['gsc_clicks']}` / `{update['gsc_impressions']}` / `{update['gsc_position']}`",
                "",
                "### Query Movement",
                "",
                f"- Winners: {update['perf_winner_queries'] or 'None'}",
                f"- Losers: {update['perf_loser_queries'] or 'None'}",
                "",
            ]
        )
        inspection = google_result.get("inspection")
        if inspection:
            lines.extend(
                [
                    "### URL Inspection",
                    "",
                    f"- Verdict: `{inspection.get('verdict')}`",
                    f"- Coverage: `{inspection.get('coverage_state')}`",
                    f"- Indexing state: `{inspection.get('indexing_state')}`",
                    "",
                ]
            )
        ahrefs = item.get("ahrefs_summary") or {}
        lines.extend(
            [
                "### Ahrefs",
                "",
                f"- Source: `{ahrefs.get('source', 'unavailable')}`",
                f"- Trend: `{ahrefs.get('trend', 'unknown')}`",
                f"- Top keyword: `{ahrefs.get('top_keyword') or ''}`",
                f"- Best position: `{ahrefs.get('best_position') or ahrefs.get('best_observed_position') or ''}`",
                f"- Estimated traffic: `{ahrefs.get('sum_traffic', '')}`",
                f"- Keyword count: `{ahrefs.get('keyword_count', '')}`",
                f"- Note: {ahrefs.get('note', '')}",
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def json_dump(data: Any, path: Path) -> None:
    path.write_text(json.dumps(data, indent=2))
