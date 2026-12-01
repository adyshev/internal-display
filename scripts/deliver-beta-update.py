#!/usr/bin/env python3
"""Stage immutable signed update bytes and propose their site promotion via PR."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
SITE='adyshev/internal-display-site'

def run(args, **kwargs):
    value=subprocess.run(args,capture_output=True,text=True,timeout=120,**kwargs)
    if value.returncode: raise ValueError('Delivery command failed.')
    return value.stdout

def immutable_put(client,bucket,key,data,content_type):
    from botocore.exceptions import ClientError
    digest=hashlib.sha256(data).hexdigest()
    try:
        existing=client.get_object(Bucket=bucket,Key=key)['Body'].read()
    except ClientError as error:
        if error.response['Error']['Code'] not in ('NoSuchKey','404'): raise
        client.put_object(Bucket=bucket,Key=key,Body=data,ContentType=content_type,
                          Metadata={'sha256':digest},IfNoneMatch='*')
        existing=client.get_object(Bucket=bucket,Key=key)['Body'].read()
    if existing!=data: raise ValueError('Immutable update already contains different bytes.')

def main():
    import boto3
    parser=argparse.ArgumentParser();parser.add_argument('--directory',type=Path,required=True);args=parser.parse_args()
    manifest=json.loads((args.directory/'update.json').read_text()); build=manifest['build']
    if type(build)!=int or build<1 or not re.fullmatch(r'[0-9a-f]{40}',manifest['commit']): raise ValueError()
    archive=manifest['archive']
    if not re.fullmatch(r'Internal-Display-\d+\.\d+\.\d+-beta-build-\d+\.zip',archive): raise ValueError()
    if hashlib.sha256((args.directory/archive).read_bytes()).hexdigest()!=manifest['sha256']: raise ValueError()
    if hashlib.sha256((args.directory/'appcast.xml').read_bytes()).hexdigest()!=manifest['feed_sha256']: raise ValueError()
    storage=boto3.client('s3'); bucket=os.environ['UPDATE_STAGING_BUCKET']
    # Private staging only. Site CI is the sole owner of the public feed pointer.
    for name in (archive,'appcast.xml','update.json'):
        immutable_put(storage,bucket,f'beta/{build}/{name}',(args.directory/name).read_bytes(),
                      'application/zip' if name==archive else 'application/xml' if name.endswith('.xml') else 'application/json')
    with tempfile.TemporaryDirectory() as temp:
        checkout=Path(temp)/'site'
        run(['gh','repo','clone',SITE,str(checkout),'--','--depth','1'])
        branch=f'codex/beta-build-{build}'
        existing=json.loads(run(['gh','pr','list','--repo',SITE,'--head',branch,'--state','all','--json','url,state']))
        if existing:
            expected={'updates/beta/update.json':args.directory/'update.json',
                      'updates/beta/appcast.xml':args.directory/'appcast.xml',
                      '.github/workflows/site-update-ci.yml':ROOT/'deployment/site-update-ci.yml',
                      'scripts/promote-update.py':ROOT/'deployment/promote-update.py',
                      'scripts/update-contract.py':ROOT/'scripts/update-contract.py'}
            if len(existing)!=1 or existing[0]['state']!='OPEN': raise ValueError('Existing PR requires reconciliation.')
            for path,source in expected.items():
                value=json.loads(run(['gh','api',f'repos/{SITE}/contents/{path}?ref={branch}']))
                if base64.b64decode(value['content'])!=source.read_bytes(): raise ValueError('Existing PR differs from staged delivery.')
            changed=json.loads(run(['gh','pr','view',branch,'--repo',SITE,'--json','files']))['files']
            if {f['path'] for f in changed} - set(expected): raise ValueError('Existing PR contains unrelated changes.')
            print('Existing site PR matches the exact delivery bytes; no branch rewrite.')
            return
        run(['git','switch','-c',branch],cwd=checkout)
        current=checkout/'updates/beta/update.json'
        if current.exists() and json.loads(current.read_text())['build']>=build: raise ValueError('Feed cannot move backwards.')
        current.parent.mkdir(parents=True,exist_ok=True)
        current.write_bytes((args.directory/'update.json').read_bytes())
        (current.parent/'appcast.xml').write_bytes((args.directory/'appcast.xml').read_bytes())
        # Bootstrap/update the reviewed site delivery code in the same PR.
        for source,target in [('site-update-ci.yml','.github/workflows/site-update-ci.yml'),
                              ('promote-update.py','scripts/promote-update.py')]:
            destination=checkout/target;destination.parent.mkdir(parents=True,exist_ok=True)
            destination.write_bytes((ROOT/'deployment'/source).read_bytes())
        (checkout/'scripts/update-contract.py').write_bytes((ROOT/'scripts/update-contract.py').read_bytes())
        run(['git','add','updates/beta','.github/workflows/site-update-ci.yml','scripts/promote-update.py','scripts/update-contract.py'],cwd=checkout)
        run(['git','-c','user.name=Internal Display Release Bot','-c','user.email='+os.environ['RELEASE_BOT_EMAIL'],
             'commit','-m',f'Publish beta build {build}'],cwd=checkout)
        run(['git','push','origin',branch],cwd=checkout)
        body=Path(temp)/'body.txt';body.write_text(f'Publish verified signed Beta build {build}.\n\nThe archive is staged privately and bound by SHA-256 to the app release. Site CI validates the feed and increasing build. Exact-commit main CI precedes promotion. No source or credentials are published.\n')
        print(run(['gh','pr','create','--repo',SITE,'--base','main','--head',branch,'--title',f'Publish Beta build {build}','--body-file',str(body)]).strip())

if __name__=='__main__':
    try: main()
    except Exception:
        print('Beta staging or site PR failed. Existing feed is unchanged; retain the signed artifact for retry.',file=sys.stderr);sys.exit(1)
