# Copyright (c) 2026 Pouria Jamali
# SPDX-License-Identifier: MIT
"""Fixed synthetic shared-channel target. Input is data, never executable code."""
import json
import sys


def run(trace):
    state = {}; causes = {}; rows = []
    for e in trace['events']:
        ch = e['channel']
        if e['kind'] in ('drop', 'withhold'):
            causes[ch] = {'kind': e['kind'], 'injection_id': e['id'], 'sequence': e['seq']}
            continue
        last = state.get(ch)
        gap = e['kind'] == 'update' and last is not None and e['seq'] != last + 1
        for route in trace['routes']:
            if route['channel'] == ch:
                rows.append({'route': route['id'], 'channel': ch, 'event': e['id'],
                             'gap': gap, 'ready': True,
                             'cause': causes.get(ch) if gap else None})
        if not gap: state[ch] = e['seq']
    return rows


if __name__ == '__main__':
    print(json.dumps(run(json.loads(sys.stdin.buffer.read(200001)))))
