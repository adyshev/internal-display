#!/usr/bin/env python3
"""Bounded exact-head CI gate for release bot site PRs; no branch protection assumption."""
import json
import os
import subprocess
import sys
import time

REPO='adyshev/internal-display-site'
def api(path,method='GET',body=None):
    command=['gh','api','--method',method,path]
    if body is not None: command+=['--input','-']
    r=subprocess.run(command,input=json.dumps(body) if body is not None else None,capture_output=True,text=True,timeout=60)
    if r.returncode: raise ValueError()
    return json.loads(r.stdout)

def main():
    build=int(sys.argv[1]);branch=f'codex/beta-build-{build}';prefix='repos/'+REPO
    prs=api(prefix+f'/pulls?state=open&head=adyshev:{branch}&base=main')
    if len(prs)!=1: raise ValueError()
    number=prs[0]['number'];head=prs[0]['head']['sha'];base=prs[0]['base']['sha']
    for _ in range(60):
        pr=api(prefix+f'/pulls/{number}')
        if pr['head']['sha']!=head or pr['base']['sha']!=base or pr['state']!='open': raise ValueError()
        if api(prefix+'/git/ref/heads/main')['object']['sha']!=base: raise ValueError()
        runs=api(prefix+f'/actions/workflows/site-update-ci.yml/runs?event=pull_request&head_sha={head}')['workflow_runs']
        if runs:
            latest=max(runs,key=lambda r:r['id'])
            if latest['status']=='completed':
                if latest['conclusion']!='success': raise ValueError()
                bindings=[p for p in latest['pull_requests'] if p['number']==number]
                if len(bindings)!=1 or bindings[0]['base']['sha']!=base or bindings[0]['head']['sha']!=head: raise ValueError()
                checks=api(prefix+f'/commits/{head}/check-runs?per_page=100')['check_runs']
                if len(checks)>=100: raise ValueError()
                relevant=[c for c in checks if c['name']!='deploy']
                if not relevant or any(c['status']!='completed' or c['conclusion']!='success' for c in relevant): raise ValueError()
                statuses=api(prefix+f'/commits/{head}/status')
                if statuses['statuses'] and statuses['state']!='success': raise ValueError()
                # Recheck base/head immediately before GitHub's atomic head-bound merge.
                current=api(prefix+f'/pulls/{number}')
                if current['base']['sha']!=base or current['head']['sha']!=head: raise ValueError()
                result=api(prefix+f'/pulls/{number}/merge','PUT',{'sha':head,'merge_method':'squash'})
                if result.get('merged') is not True: raise ValueError()
                print('Site PR merged after successful current-head CI; exact-main deployment follows.');return
        time.sleep(10)
    raise ValueError()

if __name__=='__main__':
    try: main()
    except Exception:
        print('Site PR remains available for review: missing, changed or unsuccessful CI blocks automatic merge.',file=sys.stderr);sys.exit(1)
