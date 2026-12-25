#!/usr/bin/env python3
"""Build conservative machine-readable content guidance from comparable cohorts."""

from __future__ import annotations
import argparse, json, re
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

ROOT=Path(__file__).resolve().parents[4]
CONTENT=ROOT/'x_System'/'Assistant'/'content'
FIELD_RE=re.compile(r"\|\s*([A-Za-z0-9_-]+):([^|]+)")
ID_RE=re.compile(r"^- \[[ xX]\] ((?:IDEA|CI)-[^|]+?) \|")

def master_metadata(path:Path)->dict:
    out={}
    for line in path.read_text().splitlines():
        m=ID_RE.match(line)
        if m: out[m.group(1).strip()]={x.group(1):x.group(2).strip() for x in FIELD_RE.finditer(line)}
    return out

def build(snapshots:list[dict], metadata:dict, today:date, minimum:int=5)->dict:
    cohorts=defaultdict(list)
    for s in snapshots:
        if s.get('status')!='complete' or not isinstance(s.get('impressions'),int): continue
        key=(s.get('platform'),s.get('checkpoint'),s.get('format') or metadata.get(s.get('idea_id'),{}).get('format','unknown'))
        if key[1] in {None,'legacy'}: continue
        cohorts[key].append(s)
    guidance=[]; seq=1
    for (platform,checkpoint,fmt),items in sorted(cohorts.items()):
        if len(items)<minimum: continue
        top=sorted(items,key=lambda x:(x.get('impressions',0),x.get('engagement_rate') or 0),reverse=True)[:max(3,len(items)//2)]
        for dimension in ('pillar','angle_type','source'):
            values=[metadata.get(x.get('idea_id'),{}).get(dimension) for x in top]
            values=[x for x in values if x]
            if not values: continue
            value,count=Counter(values).most_common(1)[0]
            if count<3: continue
            gid=f"LEARN-{today.isoformat()}-{seq:03d}"; seq+=1
            guidance.append({"id":gid,"platform":platform,"format":fmt,"dimension":dimension,
                "value":value,"recommendation":f"Prefer {dimension}={value} for the next comparable {platform} {fmt} test.",
                "evidence_urls":[x.get('url') for x in top if metadata.get(x.get('idea_id'),{}).get(dimension)==value],
                "supporting_posts":count,"cohort_size":len(items),"checkpoint":checkpoint,
                "confidence":"medium" if count<5 else "high","created_at":today.isoformat(),
                "expires_at":(today+timedelta(days=30)).isoformat(),"status":"active"})
    return {"schema_version":1,"generated_at":today.isoformat(),"minimum_comparable_posts":minimum,
            "active_guidance":guidance,"cohorts_evaluated":len(cohorts)}

def main()->int:
    p=argparse.ArgumentParser(); p.add_argument('--snapshots',type=Path,default=CONTENT/'_performance_snapshots.jsonl'); p.add_argument('--master',type=Path,default=CONTENT/'_master.md'); p.add_argument('--output',type=Path,default=CONTENT/'_performance_guidance.json'); p.add_argument('--minimum',type=int,default=5); p.add_argument('--dry-run',action='store_true'); a=p.parse_args()
    snaps=[json.loads(x) for x in a.snapshots.read_text().splitlines() if x.strip()]
    result=build(snaps,master_metadata(a.master),date.today(),a.minimum)
    rendered=json.dumps(result,indent=2)+"\n"
    if not a.dry_run: a.output.write_text(rendered)
    print(rendered,end=''); return 0
if __name__=='__main__': raise SystemExit(main())
