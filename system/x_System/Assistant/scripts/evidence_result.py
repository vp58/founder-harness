"""Pure, versioned source evidence. No I/O, execution, sends or authorization.

Adapters return private source records separately. This envelope holds only small
fact values, opaque identifiers and hashes, never messages, URLs or raw queries.
Freshness is derived at the point of use. Unknown values never become zero.
"""
from __future__ import annotations
import copy
import datetime as dt
import hashlib
import json
import math
import re

VERSION = 1
DEFAULT_MAX_AGE_SECONDS = 86400
STATES = {
    'read_status': {'ok', 'partial', 'unavailable', 'not_checked'},
    'coverage': {'complete', 'partial', 'unknown'},
    'finding': {'present', 'absent', 'unknown', 'conflicted'},
    'applicability': {'required', 'optional', 'not_required', 'not_due'},
}
IDENTIFIER = re.compile(r'[A-Za-z0-9_.:/-]{1,180}\Z')
HASH = re.compile(r'[0-9a-f]{64}\Z')
TIMES = ('checked_at', 'observed_at', 'last_verified_at', 'expires_at', 'window_start', 'window_end')


def scope_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                    allow_nan=False, ensure_ascii=True).encode()).hexdigest()


def timestamp(value):
    """Reject naive, missing and malformed timestamps; never assume a timezone."""
    if not isinstance(value, str):
        return None
    try:
        parsed = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            return None
        return parsed.astimezone(dt.timezone.utc)
    except (ValueError, TypeError, OverflowError):
        return None


def _instant(value):
    if value is None:
        return dt.datetime.now(dt.timezone.utc)
    if isinstance(value, dt.datetime):
        return value.astimezone(dt.timezone.utc) if value.tzinfo is not None else None
    return timestamp(value)


def _empty(reason='not_checked'):
    return dict(schema_version=VERSION, source='unknown', account='unknown', entity='unknown',
                scope_hash='', artifact_hash='', read_status='not_checked', coverage='unknown',
                finding='unknown', freshness='unknown', applicability='required', value=None,
                last_verified_value=None, failed_reads=0, pagination_complete=None,
                authoritative=False, reason=reason, references=[], **{key: None for key in TIMES})


def _fact(value):
    # Small extracted facts only. Text must be an opaque identifier, not prose or a URL.
    if value is None or type(value) is bool:
        return True
    if type(value) in (int, float):
        return math.isfinite(value)
    if isinstance(value, str):
        return bool(IDENTIFIER.fullmatch(value)) and '://' not in value
    if isinstance(value, list):
        return len(value) <= 100 and all(_fact(v) and not isinstance(v, (list, dict)) for v in value)
    if isinstance(value, dict):
        return len(value) <= 50 and all(isinstance(k, str) and IDENTIFIER.fullmatch(k)
            and not isinstance(v, (list, dict)) and _fact(v) for k, v in value.items())
    return False


def normalize(value, now=None, max_age_seconds=None):
    """Normalize conservatively; unsupported/malformed payloads become unavailable.

    Last verified value/time are retained during failure, but cannot satisfy a
    current verdict. The default freshness limit is 24 hours unless a caller
    supplies its policy TTL; an explicit expiry can only shorten that TTL.
    """
    result = _empty()
    try:
        if not isinstance(value, dict) or type(value.get('schema_version')) is not int or value['schema_version'] != VERSION:
            raise ValueError('evidence_version_unsupported')
        if value.keys() - result.keys():
            raise ValueError('evidence_fields_unsupported')
        result.update(copy.deepcopy(value))
        for key, allowed in STATES.items():
            if not isinstance(result[key], str) or result[key] not in allowed:
                raise ValueError('evidence_state_invalid')
        for key in ('source', 'account', 'entity', 'reason'):
            if not isinstance(result[key], str) or not IDENTIFIER.fullmatch(result[key]) or '://' in result[key]:
                raise ValueError('evidence_identifier_invalid')
        for key in ('scope_hash', 'artifact_hash'):
            if not isinstance(result[key], str) or (result[key] and not HASH.fullmatch(result[key])):
                raise ValueError('evidence_hash_invalid')
        if (type(result['failed_reads']) is not int or result['failed_reads'] < 0 or
                result['pagination_complete'] is not None and type(result['pagination_complete']) is not bool or
                type(result['authoritative']) is not bool or not isinstance(result['references'], list) or
                len(result['references']) > 100 or any(not _fact(ref) or not isinstance(ref, str) for ref in result['references']) or
                not _fact(result['value']) or not _fact(result['last_verified_value'])):
            raise ValueError('evidence_payload_invalid')
        instant = _instant(now)
        ttl = DEFAULT_MAX_AGE_SECONDS if max_age_seconds is None else max_age_seconds
        if instant is None or type(ttl) not in (int, float) or not math.isfinite(ttl) or ttl <= 0:
            raise ValueError('evidence_clock_invalid')
        parsed = {key: timestamp(result[key]) for key in TIMES}
        bad_time = any(result[key] is not None and parsed[key] is None for key in TIMES)
        checked, verified, observed, expiry = (parsed[key] for key in ('checked_at', 'last_verified_at', 'observed_at', 'expires_at'))
        future = any(t is not None and t > instant for t in (checked, verified, observed))
        chronology = (checked and verified and verified > checked) or (observed and checked and observed > checked)
        windows = parsed['window_start'], parsed['window_end']
        if bad_time or future or chronology or all(windows) and windows[0] > windows[1]:
            result.update(freshness='unknown', reason='evidence_time_invalid')
        elif not verified or not checked or not observed:
            result['freshness'] = 'unknown'
            if result['read_status'] == 'ok' or result['reason'] in ('not_checked', 'source_observed'):
                result['reason'] = 'verification_time_missing'
        elif (instant - verified).total_seconds() > ttl or expiry is not None and (expiry < verified or instant >= expiry):
            result.update(freshness='stale', reason='evidence_stale')
        else:
            result['freshness'] = 'fresh'
        if result['failed_reads'] or result['pagination_complete'] is False:
            if result['coverage'] == 'complete':
                result['coverage'] = 'partial'
            if result['read_status'] == 'ok':
                result['read_status'] = 'partial'
        if result['read_status'] == 'ok' and result['coverage'] != 'complete':
            result['read_status'] = 'partial'
        if result['read_status'] in ('unavailable', 'not_checked'):
            result.update(value=None, finding='unknown', coverage='unknown')
        if result['finding'] == 'absent' and (result['read_status'] != 'ok' or result['coverage'] != 'complete' or result['freshness'] != 'fresh'):
            result.update(value=None, finding='unknown')
        if result['finding'] in ('unknown', 'conflicted'):
            result['value'] = None
        if result['finding'] == 'present' and result['value'] is None:
            result.update(finding='unknown', reason='value_missing')
        return result
    except (ValueError, TypeError, OverflowError, RecursionError):
        # No raw exception text or input may leak into shared health metadata.
        invalid = _empty('evidence_invalid_or_unsupported')
        invalid['read_status'] = 'unavailable'
        return invalid


def make_result(*, now=None, max_age_seconds=None, **fields):
    value = _empty()
    value.update(fields)
    return normalize(value, now=now, max_age_seconds=max_age_seconds)


def identity(value):
    result = normalize(value)
    return scope_hash({key: result[key] for key in ('source', 'account', 'entity', 'scope_hash', 'artifact_hash', 'window_start', 'window_end')})


def verdict(value, *, now=None, max_age_seconds=None, finding=None,
            require_authoritative=False, require_complete=True):
    result = normalize(value, now=now, max_age_seconds=max_age_seconds)
    reason = None
    if result['read_status'] not in ('ok', 'partial'):
        reason = 'source_not_read'
    elif not result['scope_hash']:
        reason = 'scope_not_bound'
    elif result['freshness'] != 'fresh':
        reason = 'evidence_not_fresh'
    elif result['finding'] in ('unknown', 'conflicted'):
        reason = 'finding_unverified'
    elif finding is not None and result['finding'] != finding:
        reason = 'finding_not_established'
    elif require_authoritative and not result['authoritative']:
        reason = 'authority_not_established'
    elif require_complete and (result['read_status'] != 'ok' or result['coverage'] != 'complete'):
        reason = 'coverage_incomplete'
    elif not require_complete and result['coverage'] != 'complete' and not (result['finding'] == 'present' and result['authoritative'] and result['artifact_hash']):
        reason = 'partial_requires_exact_authoritative_fact'
    return dict(usable=reason is None, reason=reason or 'verified_scoped_finding', evidence=result)


def aggregate(results, *, now=None):
    """Preserve per-source facts; never let one successful source hide another."""
    values = [normalize(value, now=now) for value in results]
    counts = dict(required=0, optional=0, not_required=0, not_due=0,
                  verified=0, partial=0, unavailable=0, not_checked=0)
    required_missing, optional_missing = [], []
    for value in values:
        applicability = value['applicability']
        counts[applicability] += 1
        if applicability in ('not_due', 'not_required'):
            continue
        usable = verdict(value, now=now)['usable']
        if usable:
            counts['verified'] += 1
        else:
            state = value['read_status'] if value['read_status'] in ('partial', 'not_checked') else 'unavailable'
            counts[state] += 1
            (required_missing if applicability == 'required' else optional_missing).append(identity(value))
    missing = required_missing + optional_missing
    status = 'complete' if values and not missing else 'partial' if counts['verified'] else 'unavailable'
    return dict(schema_version=VERSION, status=status, counts=counts, results=values,
                required_missing=required_missing, optional_missing=optional_missing)


def latest(observations, *, now=None):
    """Latest checked time for an exact identity; tied contradictions stay conflicted."""
    grouped, clocks = {}, {}
    instant = _instant(now)
    for raw in observations:
        value = normalize(raw, now=now)
        key = identity(value)
        checked = timestamp(value['checked_at'])
        if checked is None or instant is None or checked > instant:
            # Invalid newest evidence must never disappear behind historical success.
            grouped[key] = value
            continue
        old = grouped.get(key)
        old_time = clocks.get(key)
        if old is None or old_time is None or checked > old_time:
            grouped[key] = value
            clocks[key] = checked
        elif old_time == checked and (old['finding'], old['value']) != (value['finding'], value['value']):
            value.update(finding='conflicted', value=None, reason='same_time_conflict')
            grouped[key] = value
    return list(grouped.values())
