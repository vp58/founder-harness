#!/usr/bin/env python3
"""Append a verified HubSpot or Attio business outcome to the content ledger."""
from __future__ import annotations
import argparse,hashlib,json
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT=Path(__file__).resolve().parents[4]
OUT=ROOT/'x_System'/'Assistant'/'content'/'_business_outcomes.jsonl'
HOSTS={'hubspot':{'app.hubspot.com'},'attio':{'app.attio.com'}}
TYPES={'contact','lead','demo_request','opportunity','pipeline','customer','revenue','self_reported_attribution'}

def build(idea_id,source,outcome_type,evidence_url,observed_at,amount=None,currency=None,campaign_id=None):
 host=urlparse(evidence_url).netloc.lower()
 if host not in HOSTS.get(source,set()): raise ValueError('evidence URL does not match verified source')
 if outcome_type not in TYPES: raise ValueError('unsupported outcome type')
 if amount is not None and (currency is None or amount<0): raise ValueError('amount requires non-negative value and currency')
 raw='|'.join(map(str,[idea_id,source,outcome_type,evidence_url,observed_at,amount,currency,campaign_id]))
 return {'id':'OUT-'+hashlib.sha256(raw.encode()).hexdigest()[:16],'idea_id':idea_id,'source':source,'outcome_type':outcome_type,
  'evidence_url':evidence_url,'observed_at':observed_at,'amount':amount,'currency':currency,'campaign_id':campaign_id,'verification':'source-read-required'}

def append(path:Path,item:dict)->bool:
 existing=[json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.exists() else []
 if any(x.get('id')==item['id'] for x in existing): return False
 with path.open('a') as f:f.write(json.dumps(item,sort_keys=True)+'\n')
 return True

def main()->int:
 p=argparse.ArgumentParser(); p.add_argument('--idea-id',required=True); p.add_argument('--source',choices=sorted(HOSTS),required=True); p.add_argument('--type',choices=sorted(TYPES),required=True); p.add_argument('--evidence-url',required=True); p.add_argument('--observed-at',default=datetime.now(timezone.utc).isoformat().replace('+00:00','Z')); p.add_argument('--amount',type=float); p.add_argument('--currency'); p.add_argument('--campaign-id'); p.add_argument('--output',type=Path,default=OUT); a=p.parse_args()
 item=build(a.idea_id,a.source,a.type,a.evidence_url,a.observed_at,a.amount,a.currency,a.campaign_id); changed=append(a.output,item); print(json.dumps({'changed':changed,'outcome':item},indent=2)); return 0
if __name__=='__main__': raise SystemExit(main())
