# Copyright (c) 2026 Pouria Jamali
# SPDX-License-Identifier: MIT
import json,unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from faultbench.channels import make,minimize,replay,digest

class SharedChannels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trace=json.loads((Path(__file__).parents[1]/'examples/shared-channel/trace.json').read_bytes())
    def test_real_replay_minimization_preserves_full_witness(self):
        p=make(self.trace);w=next(x for x in p['witnesses'] if x['route']=='spread-a')
        c=minimize(p,w);self.assertEqual(3,len(c['trace']['events']));self.assertEqual('REPRODUCED',replay(c,w)['status'])
        self.assertEqual(p['trace']['seed'],c['trace']['seed']);self.assertEqual(w,c['lineage']['selectedWitness'])
        self.assertEqual(2,len(c['witnesses']))
    def test_same_symptom_different_channel_rejected(self):
        p=make(self.trace);w=p['witnesses'][0];t=deepcopy(self.trace)
        for r in t['routes']:
            if r['channel']=='alpha':r['channel']='alternate'
        for e in t['events']:
            if e['channel']=='alpha':e['channel']='alternate'
        other=make(t);self.assertTrue(other['witnesses'])
        with self.assertRaisesRegex(ValueError,'mismatch'):replay(other,w)
    def test_same_symptom_other_recorded_cause_rejected(self):
        p=make(self.trace);w=p['witnesses'][0]
        for field,value in [('kind','withhold'),('id','different-injection')]:
            t=deepcopy(self.trace);next(e for e in t['events'] if e['kind']=='drop')[field]=value
            other=make(t);self.assertTrue(other['witnesses'])
            with self.assertRaisesRegex(ValueError,'mismatch'):replay(other,w)
    def test_same_channel_cause_other_route_rejected_in_lineage(self):
        p=make(self.trace);w=p['witnesses'][0];c=minimize(p,w)
        other=next(x for x in c['witnesses'] if x['route']!=w['route'])
        with self.assertRaisesRegex(ValueError,'lineage'):replay(c,other)
    def test_recovered_channel_is_not_failure(self):
        t=deepcopy(self.trace);i=next(i for i,e in enumerate(t['events']) if e['kind']=='update' and e['channel']=='alpha')
        t['events'].insert(i,{'id':'recovery','channel':'alpha','kind':'snapshot','seq':11})
        self.assertEqual([],make(t)['witnesses'])
    def test_drift_tamper_and_budget_fail_closed(self):
        p=make(self.trace);w=p['witnesses'][0]
        with self.assertRaises(ValueError):minimize(p,w,0)
        c=minimize(p,w,1);self.assertEqual('BUDGET_EXHAUSTED',c['lineage']['status'])
        x=deepcopy(p);x['config']['timeout']=3;x['sha256']=digest({k:v for k,v in x.items() if k!='sha256'})
        with self.assertRaisesRegex(ValueError,'replay mismatch'):replay(x,w)
        x=deepcopy(p);x['rows'][0]['ready']=False
        with self.assertRaisesRegex(ValueError,'digest'):replay(x,w)

if __name__=='__main__':unittest.main()
