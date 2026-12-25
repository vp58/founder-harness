#!/usr/bin/env python3
"""site-b: verify and stamp new signups for the configured mailing list.

Daily job. Finds contacts flagged site-b_audience=true (stamped by HubSpot
workflow) that have no site-b_mv_result yet, verifies each with
MillionVerifier, and stamps the result. Contacts that verify "ok" enter the
configured verified-contact list automatically if its membership rules match.

Also stamps any site-b-origin contact the workflow missed (safety net).
Read-only against MillionVerifier, two property writes per contact in HubSpot.
No email is ever sent by this script.
"""
import json, subprocess, sys, urllib.error, urllib.parse, urllib.request
from datetime import datetime

HS = 'https://api.hubapi.com'
LIST_ID = __import__('os').environ.get('VERIFIED_LIST_ID', '')      # your mailing list
MAX_PER_RUN = 500  # guard against a runaway credit burn


def secret(name):
    return subprocess.check_output(
        ['security', 'find-generic-password', '-s', 'harness-secret', '-a', name, '-w']
    ).decode().strip()


HS_TOKEN = secret('hubspot-private-app-token')
MV_KEY = secret('millionverifier-api-key')


def hs(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(HS + path, data=data, method=method, headers={
        'Authorization': 'Bearer ' + HS_TOKEN, 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            t = r.read().decode()
            return r.status, (json.loads(t) if t else {})
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:500]


def search(filters, props):
    out, after = [], None
    while True:
        body = {'filterGroups': [{'filters': filters}], 'properties': props, 'limit': 100}
        if after:
            body['after'] = after
        s, d = hs('POST', '/crm/v3/objects/contacts/search', body)
        if s != 200:
            print('search failed', s, d)
            return out
        out += d.get('results', [])
        after = d.get('paging', {}).get('next', {}).get('after')
        if not after or len(out) >= MAX_PER_RUN:
            return out


def mv(email):
    url = 'https://api.millionverifier.com/api/v3/?' + urllib.parse.urlencode(
        {'api': MV_KEY, 'email': email, 'timeout': 20})
    # Identify the verification client accurately.
    req = urllib.request.Request(url, headers={'User-Agent': 'SignupVerifier/1.0'})
    with urllib.request.urlopen(req, timeout=45) as r:
        return json.loads(r.read().decode()).get('result')


def log(*a):
    print('[' + datetime.now().strftime('%Y-%m-%d %H:%M:%S') + ']', *a, flush=True)


def main():
    props = ['email', 'site-b_audience', 'site-b_mv_result']
    no_result = {'propertyName': 'site-b_mv_result', 'operator': 'NOT_HAS_PROPERTY'}

    todo = {}
    # 1. flagged audience, not yet verified
    for r in search([{'propertyName': 'site-b_audience', 'operator': 'EQ', 'value': 'true'},
                     no_result], props):
        todo[r['id']] = r['properties']
    # 2. safety net: site-b-origin contacts the workflow has not flagged yet
    unflagged = {'propertyName': 'site-b_audience', 'operator': 'NOT_HAS_PROPERTY'}
    for f in ([{'propertyName': 'hs_analytics_first_url', 'operator': 'CONTAINS_TOKEN',
                'value': 'site-b.example'}, unflagged],
              [{'propertyName': 'hs_analytics_source_data_1', 'operator': 'CONTAINS_TOKEN',
                'value': 'site-b'}, unflagged],
              [{'propertyName': 'hs_object_source_detail_1', 'operator': 'IN', 'values': [
                  'Your sign-up form',
                  'YourMarketingOptInForm']}, unflagged]):
        for r in search(f, props):
            todo[r['id']] = r['properties']

    log('contacts needing verification:', len(todo))
    if not todo:
        return 0

    counts, inputs = {}, []
    for cid, p in list(todo.items())[:MAX_PER_RUN]:
        email = p.get('email')
        if not email:
            continue
        try:
            result = mv(email)
        except Exception as e:
            log('MV error for', email, e)
            continue
        if result not in ('ok', 'catch_all', 'unknown', 'invalid', 'disposable'):
            log('unexpected MV result', email, result)
            continue
        counts[result] = counts.get(result, 0) + 1
        inputs.append({'id': cid, 'properties': {
            'site-b_audience': 'true', 'site-b_mv_result': result}})

    for i in range(0, len(inputs), 100):
        s, d = hs('POST', '/crm/v3/objects/contacts/batch/update', {'inputs': inputs[i:i + 100]})
        if s != 200:
            log('batch update failed', s, d)
            return 1

    s, d = hs('GET', '/crm/v3/lists/' + LIST_ID)
    size = d.get('list', {}).get('size') if s == 200 else '?'
    log('stamped', len(inputs), counts, '| list size:', size)
    return 0


if __name__ == '__main__':
    sys.exit(main())
