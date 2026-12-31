# Copyright (c) 2026 Pouria Jamali
# SPDX-License-Identifier: MIT
"""Offline shared-channel evidence CLI, alongside the existing bench.py."""
import argparse,json
from pathlib import Path
from faultbench.channels import make,minimize,replay

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('trace',type=Path);p.add_argument('--out',type=Path,required=True);p.add_argument('--route',default='spread-a');a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=False)
    parent=make(json.loads(a.trace.read_bytes()))
    selected=next(w for w in parent['witnesses'] if w['route']==a.route)
    child=minimize(parent,selected)
    for name,r in [('parent',parent),('minimized',child)]: (a.out/(name+'.json')).write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8')
    result={'status':'PASS','before':len(parent['trace']['events']),'after':len(child['trace']['events']),'lineage':child['lineage'],'replay':replay(child,selected)}
    (a.out/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print(json.dumps(result,indent=2))

if __name__=='__main__':main()
