#!/usr/bin/env python3
"""Validate reviewed site metadata; deploy only the exact successful main revision."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
NS='{http://www.andymatuschak.org/xml-namespaces/sparkle}'
CONTRACT_SPEC = importlib.util.spec_from_file_location('update_contract', ROOT / 'scripts/update-contract.py')
contracts = importlib.util.module_from_spec(CONTRACT_SPEC); CONTRACT_SPEC.loader.exec_module(contracts)

def validate(data,feed,previous=None):
    expected={'schema','commit','tag','build','version','archive','sha256','feed_sha256','origin','compatibility'}
    if set(data)!=expected or data['schema']!=1 or type(data['build'])!=int or data['build']<1: raise ValueError()
    if not re.fullmatch(r'[0-9a-f]{40}',data['commit']): raise ValueError()
    if not re.fullmatch(r'\d+\.\d+\.\d+',data['version']): raise ValueError()
    if data['tag']!='v'+data['version']+'-beta.1': raise ValueError()
    architecture = contracts.architecture_for(data['compatibility'])
    contract = contracts.contract_for(architecture)
    if data['archive']!=f'Internal-Display-{data["version"]}-beta-build-{data["build"]}{contract["suffix"]}.zip': raise ValueError()
    if any(not re.fullmatch(r'[0-9a-f]{64}',data[k]) for k in ('sha256','feed_sha256')): raise ValueError()
    from urllib.parse import urlsplit
    origin=urlsplit(data['origin'])
    if origin.scheme!='https' or not origin.hostname or origin.username or origin.password or origin.port not in (None,443) or origin.path or origin.query or origin.fragment: raise ValueError()
    if previous and data['build']<=previous['build']: raise ValueError('Refusing feed rollback.')
    if len(feed)>131072 or hashlib.sha256(feed).hexdigest()!=data['feed_sha256']: raise ValueError()
    if b'<!DOCTYPE' in feed or b'<!ENTITY' in feed: raise ValueError()
    root=ET.fromstring(feed);items=root.findall('./channel/item')
    if len(items)!=1: raise ValueError()
    item=items[0];enclosure=item.find('enclosure')
    if item.findtext(NS+'version')!=str(data['build']) or item.findtext(NS+'channel')!='beta': raise ValueError()
    if item.findtext('internalDisplayCompatibility')!=data['compatibility']: raise ValueError()
    if item.findtext(NS+'minimumSystemVersion')!=contract['minimum']: raise ValueError()
    if enclosure is None or enclosure.get('url')!=data['origin']+contract['prefix']+data['archive']: raise ValueError()
    import base64
    if len(base64.b64decode(enclosure.get(NS+'edSignature',''),validate=True))!=64 or int(enclosure.get('length','0'))<=0: raise ValueError()
    return data

def api(path):
    r=subprocess.run(['gh','api',path],capture_output=True,text=True,timeout=60)
    if r.returncode: raise ValueError()
    return json.loads(r.stdout)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--base',required=True);parser.add_argument('--deploy',action='store_true');args=parser.parse_args()
    if not re.fullmatch('[0-9a-f]{40}',args.base): raise ValueError()
    path='updates/beta/update.json'
    old=subprocess.run(['git','show',args.base+':'+path],capture_output=True,text=True)
    previous=json.loads(old.stdout) if old.returncode==0 else None
    data=json.loads((ROOT/path).read_text());feed=(ROOT/'updates/beta/appcast.xml').read_bytes()
    validate(data,feed,previous)
    # This inactive S3 reference entry point is ARM-only; production Pages stages both.
    if contracts.architecture_for(data['compatibility']) != 'arm64': raise ValueError()
    if not args.deploy: print('Beta feed, immutable archive binding and increasing build validated.');return
    if os.environ.get('GITHUB_EVENT_NAME')!='push' or os.environ.get('GITHUB_REF')!='refs/heads/main': raise ValueError()
    repo='adyshev/internal-display-site';sha=os.environ['GITHUB_SHA']
    if os.environ.get('GITHUB_REPOSITORY')!=repo: raise ValueError()
    if api(f'repos/{repo}/git/ref/heads/main')['object']['sha']!=sha: raise ValueError('A newer site revision exists.')
    jobs=api(f'repos/{repo}/actions/runs/{os.environ["GITHUB_RUN_ID"]}/jobs')['jobs']
    checks=[j for j in jobs if j['name']=='site-ci']
    if len(checks)!=1 or checks[0]['conclusion']!='success' or checks[0]['head_sha']!=sha: raise ValueError()
    # Current exact main job has completed validation before entering this step.
    # Require a merged PR and its successful latest exact-head site CI as well.
    prs=api(f'repos/{repo}/commits/{sha}/pulls')
    matching=[p for p in prs if p.get('merge_commit_sha')==sha and p.get('merged_at') and p['base']['ref']=='main']
    if len(matching)!=1: raise ValueError()
    head=matching[0]['head']['sha']
    runs=api(f'repos/{repo}/actions/workflows/site-update-ci.yml/runs?event=pull_request&head_sha={head}')['workflow_runs']
    if not runs or runs[0]['conclusion']!='success' or runs[0]['status']!='completed': raise ValueError()
    if runs[0]['updated_at']>matching[0]['merged_at']: raise ValueError()
    bindings=[p for p in runs[0]['pull_requests'] if p['number']==matching[0]['number']]
    if len(bindings)!=1 or bindings[0]['head']['sha']!=head or bindings[0]['base']['sha']!=args.base: raise ValueError()
    import boto3
    from botocore.exceptions import ClientError
    s3=boto3.client('s3');stage=os.environ['UPDATE_STAGING_BUCKET'];public=os.environ['UPDATE_PUBLIC_BUCKET']
    if data['origin']!=os.environ['UPDATE_ORIGIN']: raise ValueError()
    prefix=f'beta/{data["build"]}/'
    staged=json.loads(s3.get_object(Bucket=stage,Key=prefix+'update.json')['Body'].read())
    if staged!=data or s3.get_object(Bucket=stage,Key=prefix+'appcast.xml')['Body'].read()!=feed: raise ValueError()
    archive=s3.get_object(Bucket=stage,Key=prefix+data['archive'])['Body'].read()
    if hashlib.sha256(archive).hexdigest()!=data['sha256']: raise ValueError()
    # Compare-and-swap feed protects ordering even across independent deploy runs.
    feedkey='updates/beta/appcast.xml';etag=None
    try:
        live=s3.get_object(Bucket=public,Key=feedkey);etag=live['ETag']
        livefeed=live['Body'].read();version=int(ET.fromstring(livefeed).findtext('./channel/item/'+NS+'version'))
        if version==data['build'] and livefeed==feed: print('Exact update already deployed.');return
        if version>=data['build']: raise ValueError('Refusing rollback or overwrite.')
    except ClientError as error:
        if error.response['Error']['Code'] not in ('NoSuchKey','404'): raise
    key='updates/beta/'+data['archive']
    try:
        existing=s3.get_object(Bucket=public,Key=key)['Body'].read()
        if existing!=archive: raise ValueError('Immutable archive collision.')
    except ClientError as error:
        if error.response['Error']['Code'] not in ('NoSuchKey','404'): raise
        s3.put_object(Bucket=public,Key=key,Body=archive,ContentType='application/zip',CacheControl='public,max-age=31536000,immutable',IfNoneMatch='*')
    if hashlib.sha256(s3.get_object(Bucket=public,Key=key)['Body'].read()).hexdigest()!=data['sha256']: raise ValueError()
    s3.put_object(Bucket=public,Key=feedkey,Body=feed,ContentType='application/xml',CacheControl='public,max-age=60',
                  **({'IfMatch':etag} if etag else {'IfNoneMatch':'*'}))
    if s3.get_object(Bucket=public,Key=feedkey)['Body'].read()!=feed: raise ValueError()
    print('Signed beta feed promoted after immutable archive verification.')

if __name__=='__main__':
    try: main()
    except Exception:
        print('Update validation or promotion failed; no unsafe replacement is permitted.',file=sys.stderr);sys.exit(1)
