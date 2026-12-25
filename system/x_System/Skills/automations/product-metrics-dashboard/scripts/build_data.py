#!/usr/bin/env python3
"""build_data.py: turn the raw reads into the dashboard's data file.

Inputs (all read-only reads, see SKILL.md):
  --admin     raw admin pull (pull_admin.py)
  --billing   billing.json (structured from the read-only YourProduct billing ask)
  --extra     extra.json (requests, competitors, HubSpot pipeline), hand-structured from
              their reads with sources
Output: --out  JSON consumed by the configured dashboard page.

Definitions (shown on the page too):
  real workspace   = not deactivated and not ghosted
  internal / test  = INTERNAL names below, shown apart from customers
  active N days    = any interaction in the last N days (lastInteractionAt)
  week             = Monday to Sunday, UTC, full weeks only
"""
import argparse, collections, datetime as dt, json

INTERNAL = {"YourCompany", "YourProduct System", "Internal Test Environment",
            "Internal Demo Workspace", "Verification review"}


def days(s, now):
    if not s:
        return 10 ** 6
    return (now - dt.datetime.fromisoformat(s.replace("Z", "+00:00"))).days


def weekly(series):
    wk = collections.OrderedDict()
    for x in series:
        d = dt.date.fromisoformat(x["day"][:10])
        mon = d - dt.timedelta(days=d.weekday())
        wk.setdefault(mon, []).append(x["count"])
    return [{"week": k.isoformat(), "count": sum(v)} for k, v in wk.items() if len(v) == 7]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--admin", required=True)
    ap.add_argument("--billing", required=True)
    ap.add_argument("--extra", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    adm = json.load(open(a.admin))
    now = dt.datetime.fromisoformat(adm["read_at"].replace("Z", "+00:00"))
    ws = adm["workspaces"]
    real = [w for w in ws if not (w["deactivatedAt"] or w["ghostedAt"])]
    cust = [w for w in real if w["name"] not in INTERNAL]
    o90, o30, o7 = adm["overview_90"], adm["overview_30"], adm["overview_7"]

    def active(lst, n):
        return sum(1 for w in lst if days(w["lastInteractionAt"], now) <= n)

    def bucket(m):
        return "0" if not m else "1-9" if m < 10 else "10-99" if m < 100 else "100-999" if m < 1000 else "1,000+"

    surf_active = collections.Counter()
    for w in cust:
        if days(w["lastInteractionAt"], now) <= 30:
            for s in w["interactedVia"] or []:
                surf_active[s] += 1
    int_msgs_90 = sum(t["messageCount"] for t in o90["topWorkspacesByMessages"] if t["name"] == "YourCompany")
    top_cust = sorted(cust, key=lambda w: -w["messageCount"])[:15]
    tools_ext = [r for r in adm.get("activity_tools", []) if r["workspaceName"] not in INTERNAL]
    tool_calls = collections.Counter(r["objectLabel"] for r in tools_ext if r["action"] == "tool_call.executed")
    tool_ws = collections.defaultdict(set)
    for r in tools_ext:
        tool_ws[r["objectLabel"]].add(r["workspaceName"])
    sample_span = [tools_ext[-1]["occurredAt"][:10], tools_ext[0]["occurredAt"][:10]] if tools_ext else None
    hb = adm["hb_engagement"]

    data = {
        "read_at": adm["read_at"],
        "traction": {
            "total_workspaces": o90["totalWorkspaces"], "total_users": o90["totalUsers"],
            "deactivated": sum(1 for w in ws if w["deactivatedAt"]),
            "deactivated_abuse": sum(1 for w in ws if w["deactivationReason"] == "abuse"),
            "ghosted_only": sum(1 for w in ws if w["ghostedAt"] and not w["deactivatedAt"]),
            "real_workspaces": len(real), "customer_workspaces": len(cust),
            "customer_members": sum(w["memberCount"] for w in cust),
            "active7": active(cust, 7), "active30": active(cust, 30), "active90": active(cust, 90),
            "signups7": o90["signupsLast7Days"], "signups30": o90["signupsLast30Days"],
            "messages_all_time": o90["totalMessages"],
            "messages_90d": sum(x["count"] for x in o90["messagesPerDay"]),
            "internal_messages_90d": int_msgs_90,
            "weekly_messages": weekly(o90["messagesPerDay"]),
            "weekly_signups": weekly(o90["signupsPerDay"]),
            "created_by_month_all": sorted(collections.Counter(w["createdAt"][:7] for w in ws).items()),
            "created_by_month_real": sorted(collections.Counter(w["createdAt"][:7] for w in real).items()),
            "credit_value_90d_usd": round(o90["totalSpendCents"] / 100),
            "credit_value_30d_usd": round(o30["totalSpendCents"] / 100),
            "top_customers": [{"name": w["name"], "messages": w["messageCount"], "members": w["memberCount"],
                               "via": w["interactedVia"], "plan": w["planName"],
                               "last": (w["lastInteractionAt"] or "")[:10]} for w in top_cust],
        },
        "segments": {
            "by_messages": collections.Counter(bucket(w["messageCount"]) for w in cust),
            "by_engagement": collections.Counter(w["engagement"] for w in cust),
            "by_members": collections.Counter("1" if w["memberCount"] <= 1 else "2-5" if w["memberCount"] <= 5
                                              else "6-20" if w["memberCount"] <= 20 else "21+" for w in cust),
            "with_tools": sum(1 for w in cust if w["toolCount"] > 0),
            "with_scheduled": sum(1 for w in cust if w["scheduledCount"] > 0),
            "paying_admin": [w["name"] for w in ws if w["planName"]],
        },
        "surfaces": {
            "active30_customer_workspaces": active(cust, 30),
            "by_surface_active30": surf_active,
            "by_surface_all_real": collections.Counter(s for w in cust for s in (w["interactedVia"] or [])),
            "install_surface": collections.Counter(w["surface"] or "none (web or text)" for w in cust),
            "heartbeat_by_channel": [{"channel": c["key"], "delivered": c["rates"]["delivered"],
                                      "responded": c["rates"]["respondedRate"]} for c in hb["byChannel"]],
            "heartbeat_summary": hb["summary"],
        },
        "integrations": {
            "top_tools": {str(r): [{"name": t["name"], "calls": t["callCount"]} for t in adm[f"overview_{r}"]["topTools"]]
                          for r in (7, 30, 90)},
            "customer_sample": {"span": sample_span,
                                "calls": tool_calls.most_common(12),
                                "workspaces": sorted(((k, len(v)) for k, v in tool_ws.items()), key=lambda x: -x[1])[:12]},
            "top_skills": {str(r): [{"skill": t["skillKey"], "loads": t["loadCount"]} for t in adm[f"overview_{r}"]["topSkills"]]
                           for r in (7, 30)},
        },
        "billing": json.load(open(a.billing)),
        **json.load(open(a.extra)),
    }
    txt = json.dumps(data, indent=1, default=dict, ensure_ascii=False)
    txt = txt.replace(" \u2014 ", ": ").replace("\u2014", ", ").replace("–", "-")  # no long dashes
    open(a.out, "w").write(txt)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
