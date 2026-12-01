#!/usr/bin/env python3
"""Configure only an ephemeral hosted-runner keychain; never print secret errors."""
import base64
import os
from pathlib import Path
import secrets
import subprocess
import sys

def run(args):
    if subprocess.run(args,capture_output=True,timeout=90).returncode: raise ValueError()

def main():
    if os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted': raise ValueError()
    root=Path(os.environ['RUNNER_TEMP']);keychain=root/'internal-display-signing.keychain-db'
    if sys.argv[1:] == ['--cleanup']:
        run(['security','delete-keychain',str(keychain)]);return
    password=secrets.token_urlsafe(32);p12=root/'internal-display-signing.p12';p8=root/'internal-display-notary.p8'
    try:
        p12.write_bytes(base64.b64decode(os.environ['DEVELOPER_ID_P12'],validate=True));p12.chmod(0o600)
        p8.write_text(os.environ['NOTARY_PRIVATE_KEY']);p8.chmod(0o600)
        run(['security','create-keychain','-p',password,str(keychain)])
        run(['security','set-keychain-settings','-lut','21600',str(keychain)])
        run(['security','unlock-keychain','-p',password,str(keychain)])
        run(['security','import',str(p12),'-P',os.environ['DEVELOPER_ID_PASSWORD'],'-A','-t','cert','-f','pkcs12','-k',str(keychain)])
        run(['security','set-key-partition-list','-S','apple-tool:,apple:,codesign:','-s','-k',password,str(keychain)])
        run(['security','list-keychains','-d','user','-s',str(keychain)])
        run(['security','default-keychain','-d','user','-s',str(keychain)])
        run(['xcrun','notarytool','store-credentials','internal-display-ci','--key',str(p8),'--key-id',os.environ['NOTARY_KEY_ID'],
             '--issuer',os.environ['NOTARY_ISSUER_ID'],'--keychain',str(keychain)])
    finally:
        p12.unlink(missing_ok=True);p8.unlink(missing_ok=True)

if __name__=='__main__':
    try: main()
    except Exception:
        print('Ephemeral signing setup failed. Secret command output is suppressed.',file=sys.stderr);sys.exit(1)
