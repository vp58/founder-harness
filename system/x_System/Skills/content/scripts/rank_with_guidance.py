#!/usr/bin/env python3
"""Score content candidates with active, platform-specific learning guidance."""
from __future__ import annotations
import argparse,json
from datetime import date
from pathlib import Path

def applicable(candidate:dict,guidance:dict,platform:str,fmt:str,today:date)->list[dict]:
    out=[]
    for g in guidance.get('active_guidance',[]):
        if g.get('status')!='active' or g.get('platform')!=platform: continue
        if g.get('format') not in {fmt,'unknown',None}: continue
        if g.get('expires_at') and date.fromisoformat(g['expires_at'])<today: continue
        if candidate.get(g.get('dimension'))==g.get('value'): out.append(g)
    return out

def score(candidate:dict,guidance:dict,platform:str,fmt:str,today:date)->dict:
    base=int(candidate.get('idea_score') or 0); hits=applicable(candidate,guidance,platform,fmt,today)
    boost=min(3,len(hits)); return {**candidate,'base_score':base,'learning_boost':boost,
        'selection_score':base+boost,'learning_applied':[x['id'] for x in hits] or ['none-insufficient-evidence']}

def main()->int:
    p=argparse.ArgumentParser(); p.add_argument('--candidate',action='append',required=True,help='JSON object'); p.add_argument('--guidance',type=Path,required=True); p.add_argument('--platform',required=True); p.add_argument('--format',required=True); a=p.parse_args()
    g=json.loads(a.guidance.read_text()); ranked=[score(json.loads(x),g,a.platform,a.format,date.today()) for x in a.candidate]
    print(json.dumps(sorted(ranked,key=lambda x:x['selection_score'],reverse=True),indent=2)); return 0
if __name__=='__main__': raise SystemExit(main())
