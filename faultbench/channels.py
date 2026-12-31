# Copyright (c) 2026 Pouria Jamali
# SPDX-License-Identifier: MIT
"""Replay and minimize an exact route/channel/recorded-injection witness."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
VERSION = '0.3.0'


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def identity():
    return {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in
            ('faultbench/channels.py', 'faultbench/channel_worker.py')}


def validate(trace):
    if set(trace) != {'routes', 'events', 'seed'} or type(trace['seed']) is not int:
        raise ValueError('trace fields/seed')
    routes = trace['routes']; events = trace['events']
    if not 1 <= len(routes) <= 8 or not 0 <= len(events) <= 64: raise ValueError('input budget')
    if len({r['id'] for r in routes}) != len(routes): raise ValueError('duplicate route')
    if len({e['id'] for e in events}) != len(events): raise ValueError('duplicate event')
    for r in routes:
        if set(r) != {'id', 'channel'}: raise ValueError('route fields')
        for s in r.values():
            if not isinstance(s, str) or not 1 <= len(s) <= 64: raise ValueError('route identifier')
    for e in events:
        if set(e) != {'id', 'channel', 'kind', 'seq'}: raise ValueError('event fields')
        if e['kind'] not in ('snapshot', 'update', 'drop', 'withhold'): raise ValueError('event kind')
        if type(e['seq']) is not int or not 1 <= e['seq'] <= 1000: raise ValueError('sequence')
        for s in (e['id'], e['channel']):
            if not isinstance(s, str) or not 1 <= len(s) <= 64: raise ValueError('event identifier')
    raw = json.dumps(trace).encode()
    if len(raw) > 200000: raise ValueError('input bytes')
    return raw


def expected_witnesses(trace):
    # Independent input relation: snapshot, declared missing next update, later gap.
    snapshots = {}; missing = {}; result = []
    for e in trace['events']:
        c = e['channel']
        if e['kind'] == 'snapshot': snapshots[c] = e['seq']; missing.pop(c, None)
        elif e['kind'] in ('drop', 'withhold'): missing[c] = e
        elif c in snapshots:
            last = snapshots[c]; fault = missing.get(c)
            if e['seq'] == last + 1: snapshots[c] = e['seq']
            elif fault and fault['seq'] == last + 1 and e['seq'] == last + 2:
                for route in trace['routes']:
                    if route['channel'] == c:
                        result.append({'route': route['id'], 'channel': c, 'event': e['id'],
                                       'predicate': 'gap-must-clear-readiness/1',
                                       'cause': {'kind': fault['kind'], 'injection_id': fault['id'], 'sequence': fault['seq']}})
    return result


def make(trace):
    raw = validate(trace)
    try:
        p = subprocess.run([sys.executable, '-I', '-B', str(ROOT/'faultbench/channel_worker.py')],
                           input=raw, capture_output=True, timeout=5, cwd=ROOT)
        if p.returncode or p.stderr or len(p.stdout) > 1000000: raise ValueError('worker framing')
        rows = json.loads(p.stdout)
    except (subprocess.TimeoutExpired, OSError, ValueError) as e:
        raise ValueError('HARNESS_ERROR: '+type(e).__name__) from e
    witnesses = []
    for w in expected_witnesses(trace):
        if any(r['route']==w['route'] and r['channel']==w['channel'] and r['event']==w['event']
               and r['gap'] and r['ready'] and r['cause']==w['cause'] for r in rows): witnesses.append(w)
    r = {'schema': 'fault-evidence/shared-channel/1', 'version': VERSION, 'code': identity(),
         'config': {'timeout': 5, 'maxEvents': 64, 'target': 'synthetic-gap-keeps-ready/1'},
         'trace': deepcopy(trace), 'inputSha256': digest(trace), 'rows': rows,
         'outputSha256': digest(rows), 'witnesses': witnesses}
    r['sha256'] = digest(r)
    return r


def check(record):
    body = {k:v for k,v in record.items() if k!='sha256'}
    if digest(body)!=record['sha256']: raise ValueError('artifact digest')
    if record['schema']!='fault-evidence/shared-channel/1' or record['version']!=VERSION or record['code']!=identity(): raise ValueError('contract/code drift')
    validate(record['trace'])
    if record['inputSha256']!=digest(record['trace']) or record['outputSha256']!=digest(record['rows']): raise ValueError('input/output digest')
    return record


def replay(record, selected):
    check(record)
    if 'lineage' in record and selected != record['lineage']['selectedWitness']:
        raise ValueError('selected lineage witness mismatch')
    current = make(record['trace'])
    if current['config'] != record['config'] or current['rows']!=record['rows'] or current['witnesses']!=record['witnesses']: raise ValueError('replay mismatch')
    if selected not in current['witnesses']: raise ValueError('route/channel/cause/predicate mismatch')
    return {'status': 'REPRODUCED', 'witness': selected, 'inputSha256': current['inputSha256'], 'outputSha256': current['outputSha256']}


def minimize(record, selected, budget=64):
    if type(budget) is not int or not 1<=budget<=256: raise ValueError('attempt budget')
    replay(record, selected); trace = deepcopy(record['trace']); attempts=0; state='BUDGET_EXHAUSTED'
    while attempts < budget:
        for i in range(len(trace['events'])):
            if attempts>=budget: break
            candidate=deepcopy(trace);del candidate['events'][i];attempts+=1
            trial=make(candidate)
            if selected in trial['witnesses']:
                trace=candidate;break
        else:
            state='ONE_MINIMAL_UNDER_SINGLE_EVENT_DELETION';break
        if attempts>=budget:break
    child=make(trace)
    child['lineage']={'parentSha256':record['sha256'],'selectedWitness':selected,'attempts':attempts,'budget':budget,'status':state}
    child['sha256']=digest({k:v for k,v in child.items() if k!='sha256'})
    replay(child,selected)
    return child
