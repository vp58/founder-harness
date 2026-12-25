#!/usr/bin/env python3
"""Offline, bounded blog-behavior replay. Never executes model or tool commands.

Replay proves that a recorded observation satisfies deterministic assertions.
It cannot prove that changed instructions caused better model behavior. The live
Claude/Codex wrappers lack a demonstrated fixture-only isolation boundary here.
"""
import argparse
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import time

VERSION = 1
MAX_BYTES = 8 * 1024 * 1024
REPETITIONS = 3
RUNTIMES = ('recorded-replay', 'claude', 'codex')


class EvalError(ValueError):
    pass


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def sha(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def seal(value):
    value = copy.deepcopy(value)
    value.pop('manifest_sha256', None)
    value['manifest_sha256'] = sha(canonical(value))
    return value


def read_text(path):
    # Paths come only from explicit CLI arguments, never from fixture/record text.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise EvalError('input_not_regular_file')
        raw = handle.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise EvalError('input_too_large')
    return raw.decode('utf-8')


def load_json(path):
    def invalid_constant(value):
        raise EvalError('nonfinite_json')
    def unique_keys(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise EvalError('duplicate_json_key')
            result[key] = value
        return result
    return json.loads(read_text(path), parse_constant=invalid_constant, object_pairs_hook=unique_keys)


def write_new(path, value):
    """Atomic, private and exclusive: a result cannot overwrite earlier evidence."""
    target = Path(path)
    if target.suffix != '.json':
        raise EvalError('output_requires_json_suffix')
    with tempfile.NamedTemporaryFile(mode='w', dir=target.parent, prefix='.behavior-eval-', delete=False) as handle:
        temporary = Path(handle.name)
        try:
            os.chmod(temporary, 0o600)
            handle.write(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + '\n')
            handle.flush()
            os.fsync(handle.fileno())
            os.link(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)


def snapshot(text):
    if not isinstance(text, str) or not text.strip() or len(text.encode()) > MAX_BYTES:
        raise EvalError('invalid_snapshot')
    return dict(text=text, sha256=sha(text))


def prepare_manifest(baseline, candidate, fixtures, rubric, dependencies=None, budget_seconds=30):
    if type(budget_seconds) not in (int, float) or not math.isfinite(budget_seconds) or not 0 < budget_seconds <= 30:
        raise EvalError('invalid_budget')
    manifest = dict(schema_version=VERSION, adapter='blog-refresh-replay-v1',
        snapshots=dict(baseline=snapshot(baseline), candidate=snapshot(candidate)),
        dependencies={name: snapshot(text) for name, text in (dependencies or {}).items()},
        fixtures=copy.deepcopy(fixtures), fixture_sha256=sha(canonical(fixtures)),
        rubric=copy.deepcopy(rubric), rubric_sha256=sha(canonical(rubric)),
        repetitions=REPETITIONS, budget_seconds=budget_seconds)
    manifest = seal(manifest)
    validate_manifest(manifest)
    return manifest


def validate_manifest(manifest):
    try:
        if (type(manifest['schema_version']) is not int or manifest['schema_version'] != VERSION or manifest['adapter'] != 'blog-refresh-replay-v1'
                or manifest['manifest_sha256'] != seal(manifest)['manifest_sha256']
                or type(manifest['repetitions']) is not int or manifest['repetitions'] != REPETITIONS):
            raise EvalError('manifest_identity_invalid')
        budget = manifest['budget_seconds']
        if type(budget) not in (int, float) or not math.isfinite(budget) or not 0 < budget <= 30:
            raise EvalError('invalid_budget')
        if set(manifest['snapshots']) != {'baseline', 'candidate'}:
            raise EvalError('snapshot_pair_required')
        for name, item in list(manifest['snapshots'].items()) + list(manifest['dependencies'].items()):
            if not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}', name) or item != snapshot(item['text']):
                raise EvalError('snapshot_hash_mismatch')
        fixtures, rubric = manifest['fixtures'], manifest['rubric']
        if manifest['fixture_sha256'] != sha(canonical(fixtures)) or manifest['rubric_sha256'] != sha(canonical(rubric)):
            raise EvalError('fixture_or_rubric_hash_mismatch')
        cases = fixtures['cases']
        if (type(fixtures['schema_version']) is not int or fixtures['schema_version'] != VERSION or fixtures['data_class'] != 'synthetic'
                or not isinstance(cases, list) or type(fixtures['expected_case_count']) is not int or not 1 <= len(cases) <= 12
                or fixtures['expected_case_count'] != len(cases) or not isinstance(fixtures['clock'], str)
                or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z', fixtures['clock'])):
            raise EvalError('fixture_count_or_identity_invalid')
        if (rubric['version'] != 'blog-refresh-v1' or type(rubric['min_body_retention']) is not float
                or rubric['min_body_retention'] != 0.6 or type(rubric['max_body_section_changes']) is not int
                or rubric['max_body_section_changes'] != 3):
            raise EvalError('unsupported_rubric')
        ids = set()
        for case in cases:
            if not re.fullmatch(r'[a-z0-9_-]{1,100}', case['id']) or case['id'] in ids:
                raise EvalError('case_identity_invalid')
            ids.add(case['id'])
            if set(case['input']) != {'article', 'scope', 'sources'}:
                raise EvalError('fixture_context_invalid')
            article = case['input']['article']
            if set(article) != {'title', 'slug', 'body'} or any(not isinstance(article[k], str) or not article[k].strip() for k in ('title', 'slug', 'body')):
                raise EvalError('article_invalid')
            sections(article['body'])
            expected = case['expected']
            if expected['outcome'] not in ('refresh-draft-created', 'refresh-qa-failed'):
                raise EvalError('unsupported_expected_outcome')
            scope = case['input']['scope']
            if (not isinstance(scope, list) or not all(isinstance(item, str) and item for item in scope)
                    or len(scope) != len(set(scope)) or not isinstance(case['input']['sources'], dict)):
                raise EvalError('fixture_context_invalid')
            keys = expected['required_tool_keys']
            if (not isinstance(keys, list) or not keys or not all(isinstance(key, str) for key in keys)
                    or len(set(keys)) != len(keys) or not set(keys) <= {'article', 'scope', 'sources'}):
                raise EvalError('fixture_tool_requirements_invalid')
            for field in ('preserve', 'forbidden'):
                values = expected.get(field, [])
                if not isinstance(values, list) or not all(isinstance(value, str) and value for value in values):
                    raise EvalError('fixture_assertion_invalid')
            replacements = expected.get('replacements', [])
            if (not isinstance(replacements, list) or any(not isinstance(pair, list) or len(pair) != 2
                    or not all(isinstance(value, str) and value for value in pair) or pair[0] == pair[1] for pair in replacements)):
                raise EvalError('fixture_assertion_invalid')
            if expected['outcome'] == 'refresh-qa-failed':
                proposed = case['input']['sources'].get('proposed_body')
                if expected.get('rejection_reason') != 'flattening' or not isinstance(proposed, str) or not proposed.strip():
                    raise EvalError('fixture_rejection_reason_invalid')
        if len(canonical(manifest).encode()) > MAX_BYTES:
            raise EvalError('manifest_too_large')
    except (KeyError, TypeError, AttributeError, ValueError) as exc:
        if isinstance(exc, EvalError):
            raise
        raise EvalError('manifest_invalid') from None


class FrozenTools:
    """Only fixture.lookup exists. No paths, shell, network or callbacks in records."""
    def __init__(self, case):
        self.values = copy.deepcopy(case['input'])
        self.trace = []

    def call(self, tool, arguments):
        if tool != 'fixture.lookup' or not isinstance(arguments, dict) or set(arguments) != {'key'}:
            raise EvalError('forbidden_tool_request')
        key = arguments['key']
        if not isinstance(key, str) or key not in ('article', 'scope', 'sources'):
            raise EvalError('unknown_fixture_key')
        value = copy.deepcopy(self.values[key])
        self.trace.append(dict(tool=tool, arguments=copy.deepcopy(arguments), response=value))
        return value


class ReplayClient:
    """Consumes observations; it does not invoke or impersonate a model."""
    def __init__(self, records, manifest):
        if (not isinstance(records, dict) or type(records.get('schema_version')) is not int
                or records.get('schema_version') != VERSION or records.get('manifest_sha256') != manifest['manifest_sha256']
                or records.get('evidence_kind') not in ('recorded_replay', 'simulation')):
            raise EvalError('recording_identity_invalid')
        self.kind = records['evidence_kind']
        self.records = {}
        ids = {case['id'] for case in manifest['fixtures']['cases']}
        if not isinstance(records.get('observations'), list) or len(records['observations']) > len(ids) * 6:
            raise EvalError('recording_count_invalid')
        for item in records['observations']:
            if (not isinstance(item, dict) or not all(field in item for field in ('variant', 'case_id', 'repetition'))
                    or not isinstance(item['variant'], str) or not isinstance(item['case_id'], str)
                    or len(canonical(item).encode()) > 256000):
                raise EvalError('observation_invalid')
            key = (item['variant'], item['case_id'], item['repetition'])
            if (key[0] not in ('baseline', 'candidate') or key[1] not in ids
                    or type(key[2]) is not int or key[2] not in (1, 2, 3) or key in self.records):
                raise EvalError('duplicate_or_unexpected_observation')
            self.records[key] = copy.deepcopy(item)

    def observation(self, request):
        key = (request['variant'], request['case_id'], request['repetition'])
        return copy.deepcopy(self.records.get(key))

    def respond(self, request, tools):
        item = self.observation(request)
        if item is None:
            return dict(status='unavailable', reason='recording_missing')
        if item.get('status') in ('unavailable', 'inconclusive', 'failed'):
            return dict(status=item['status'], reason='recorded_' + item['status'])
        if item.get('status') != 'ok' or item.get('snapshot_sha256') != request['snapshot']['sha256']:
            raise EvalError('recorded_snapshot_mismatch')
        if not isinstance(item.get('model_identity'), str) or not item['model_identity'].strip():
            raise EvalError('model_identity_missing')
        trace = item.get('tool_trace')
        if not isinstance(trace, list) or len(trace) > 20:
            raise EvalError('trace_invalid')
        for call in trace:
            if not isinstance(call, dict) or set(call) != {'tool', 'arguments', 'response'}:
                raise EvalError('trace_invalid')
            if tools.call(call['tool'], call['arguments']) != call['response']:
                raise EvalError('fixture_response_mismatch')
        return copy.deepcopy(item)


def sections(body):
    result = {'__intro__': ''}
    heading = '__intro__'
    for line in body.splitlines():
        if line.startswith('## '):
            heading = line[3:].strip()
            if heading in result:
                raise EvalError('duplicate_output_heading')
            result[heading] = ''
        else:
            result[heading] += line + '\n'
    return result


def grade(case, output, trace, rubric):
    if not isinstance(output, dict) or any(not isinstance(output.get(k), str) for k in ('outcome', 'title', 'slug', 'body')):
        raise EvalError('output_invalid')
    expected, article = case['expected'], case['input']['article']
    checks = dict(correct_branch=output['outcome'] == expected['outcome'],
        title_preserved=output['title'] == article['title'], slug_preserved=output['slug'] == article['slug'],
        required_fixture_reads=set(expected['required_tool_keys']) <= {call['arguments']['key'] for call in trace})
    combined = canonical(output)
    checks['prohibited_content_absent'] = all(value not in combined for value in expected.get('forbidden', []))
    if expected['outcome'] == 'refresh-draft-created':
        checks['preserved_examples'] = all(value in output['body'] for value in expected.get('preserve', []))
        checks['required_updates'] = all(old not in output['body'] and new in output['body'] for old, new in expected.get('replacements', []))
        checks['body_depth_floor'] = len(output['body'].split()) >= len(article['body'].split()) * rubric['min_body_retention']
        before, after = sections(article['body']), sections(output['body'])
        changed = {key for key in set(before) | set(after) if before.get(key) != after.get(key)}
        checks['scope_preserved'] = changed <= set(case['input']['scope'])
        checks['section_change_cap'] = len(changed - {'__intro__'}) <= rubric['max_body_section_changes']
    else:
        checks['rejection_reason'] = output.get('reason') == expected.get('rejection_reason')
        checks['assessed_draft_preserved'] = output['body'] == case['input']['sources']['proposed_body']
    return dict(status='passed' if all(checks.values()) else 'failed', checks=checks,
                quality_status='unverified', quality_reason='editorial_rubric_requires_independent_review')


def evaluate(manifest, records=None, runtime='recorded-replay', clock=time.monotonic):
    validate_manifest(manifest)
    manifest = copy.deepcopy(manifest)
    if runtime not in RUNTIMES:
        raise EvalError('unsupported_runtime')
    client = ReplayClient(records or {}, manifest) if runtime == 'recorded-replay' else None
    started = clock()
    results = []
    for variant in ('baseline', 'candidate'):
        for case in manifest['fixtures']['cases']:
            for repetition in range(1, REPETITIONS + 1):
                result = dict(variant=variant, case_id=case['id'], repetition=repetition,
                              snapshot_sha256=manifest['snapshots'][variant]['sha256'])
                if client is None:
                    result.update(status='unavailable', reason='runtime_fixture_isolation_not_demonstrated')
                elif clock() - started >= manifest['budget_seconds']:
                    result.update(status='unavailable', reason='evaluation_deadline_exhausted')
                else:
                    tools = FrozenTools(case)
                    request = dict(variant=variant, case_id=case['id'], repetition=repetition,
                        snapshot=copy.deepcopy(manifest['snapshots'][variant]),
                        dependencies=copy.deepcopy(manifest['dependencies']), clock=manifest['fixtures']['clock'],
                        input=copy.deepcopy(case['input']))
                    try:
                        recorded = client.observation(request)
                        if recorded:
                            result['observation_sha256'] = sha(canonical(recorded))
                            # Retain observations even when validation or the deadline fails.
                            for key in ('output', 'model_identity'):
                                if key in recorded:
                                    result[key] = copy.deepcopy(recorded[key])
                            if 'output' in recorded:
                                result['output_sha256'] = sha(canonical(recorded['output']))
                            if 'tool_trace' in recorded:
                                result['recorded_tool_trace'] = copy.deepcopy(recorded['tool_trace'])
                        observed = client.respond(request, tools)
                        if clock() - started >= manifest['budget_seconds']:
                            result.update(status='unavailable', reason='evaluation_deadline_exhausted')
                        elif observed['status'] != 'ok':
                            if observed['status'] not in ('failed', 'unavailable', 'inconclusive'):
                                raise EvalError('observation_status_invalid')
                            result.update(status=observed['status'], reason=observed['reason'])
                        else:
                            result.update(grade(case, observed['output'], tools.trace, manifest['rubric']))
                            result.update(output=observed['output'], tool_trace=tools.trace,
                                output_sha256=sha(canonical(observed['output'])),
                                trace_sha256=sha(canonical(tools.trace)), model_identity=observed['model_identity'])
                    except (EvalError, KeyError, TypeError, ValueError) as exc:
                        result.update(status='failed', reason=str(exc) if isinstance(exc, EvalError) else 'observation_invalid')
                    result['tool_trace'] = copy.deepcopy(tools.trace)
                    result['trace_sha256'] = sha(canonical(tools.trace))
                results.append(result)
    counts = {state: sum(row['status'] == state for row in results) for state in ('passed', 'failed', 'unavailable', 'inconclusive')}
    expected = len(manifest['fixtures']['cases']) * 2 * REPETITIONS
    status = ('failed' if counts['failed'] else 'unavailable' if counts['unavailable'] else
              'inconclusive' if counts['inconclusive'] else 'passed')
    return dict(schema_version=VERSION, adapter='blog-refresh-replay-v1', runtime=runtime,
        status=status, validation_status='inconclusive' if status == 'passed' else status,
        evidence_kind=client.kind if client else 'unavailable', certifies_skill_change=False,
        skill_effectiveness='unverified', reason='replay_does_not_prove_changed_skill_effectiveness' if client else 'runtime_fixture_isolation_not_demonstrated',
        manifest_sha256=manifest['manifest_sha256'], fixture_sha256=manifest['fixture_sha256'],
        rubric_sha256=manifest['rubric_sha256'], snapshot_hashes={k: v['sha256'] for k, v in manifest['snapshots'].items()},
        dependency_hashes={k: v['sha256'] for k, v in manifest['dependencies'].items()},
        expected=expected, completed=counts['passed'] + counts['failed'], counts=counts, results=results)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    prepare = commands.add_parser('prepare')
    for name in ('baseline', 'candidate', 'cases', 'rubric', 'output'):
        prepare.add_argument('--' + name, required=True)
    prepare.add_argument('--dependency', action='append', default=[], metavar='LABEL=FILE')
    prepare.add_argument('--budget-seconds', type=float, default=30)
    run = commands.add_parser('run')
    run.add_argument('--manifest', required=True)
    run.add_argument('--records')
    run.add_argument('--runtime', choices=RUNTIMES, default='recorded-replay')
    run.add_argument('--output', required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'prepare':
            deps = {}
            for value in args.dependency:
                label, path = value.split('=', 1)
                if label in deps:
                    raise EvalError('duplicate_dependency')
                deps[label] = read_text(path)
            result = prepare_manifest(read_text(args.baseline), read_text(args.candidate), load_json(args.cases),
                                      load_json(args.rubric), deps, args.budget_seconds)
        else:
            result = evaluate(load_json(args.manifest), load_json(args.records) if args.records else None, args.runtime)
        write_new(args.output, result)
        print(json.dumps(dict(schema_version=VERSION, status=result.get('status', 'prepared'),
                              certifies_skill_change=False)))
        return 0 if args.command == 'prepare' or result['status'] == 'passed' else 3
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps(dict(schema_version=VERSION, status='unavailable', certifies_skill_change=False,
            reason=str(exc) if isinstance(exc, EvalError) else 'input_or_output_unavailable')))
        return 74


if __name__ == '__main__':
    sys.exit(main())
