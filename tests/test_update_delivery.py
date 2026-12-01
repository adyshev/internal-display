"""Synthetic release and feed failures; never sign, deploy or touch live hardware."""
import base64
import copy
import hashlib
import importlib.util
import sys
from pathlib import Path
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,ROOT/path);value=importlib.util.module_from_spec(spec)
    sys.modules[name]=value;spec.loader.exec_module(value);return value
prepare=module('prepare_update','scripts/prepare-beta-update.py')
promote=module('promote_update','deployment/promote-update.py')

class DeliveryPermissions(unittest.TestCase):
    def test_provenance_endpoints_have_read_only_permissions(self):
        import re
        workflow = (ROOT/'.github/workflows/beta-delivery.yml').read_text()
        block = workflow.split('permissions:\n',1)[1].split('jobs:',1)[0]
        scopes = dict(re.findall(r'^  ([a-z-]+): ([a-z]+)$', block, re.M))
        self.assertEqual(scopes, {'contents':'read','actions':'read','pull-requests':'read'})

class ReleaseGate(unittest.TestCase):
    def setUp(self):
        self.commit='a'*40
        self.release={'draft':False,'prerelease':True,'tag_name':'v1.5.6-beta.1','target_commitish':self.commit}
        self.run={'id':2,'run_attempt':1,'head_sha':self.commit,'event':'push','head_branch':'main',
                  'path':prepare.policy.WORKFLOW,'status':'completed','conclusion':'success'}
    def test_client_generator_and_promotion_share_compatibility(self):
        import json
        import shutil
        import subprocess
        if sys.platform != 'darwin' or not shutil.which('swiftc'):
            self.skipTest('macOS Swift required for shared contract validation')
        self.assertEqual(prepare.contracts.CONTRACTS, promote.contracts.CONTRACTS)
        harness = r'''import Foundation
let profiles: [String: UpdateArchitecture] = ["arm64": .appleSilicon, "x86_64": .intel]
let values = profiles.mapValues { ["compatibility": $0.compatibility, "feedPath": $0.feedPath] }
let encoded = try! JSONSerialization.data(withJSONObject: values, options: [.sortedKeys])
print(String(data: encoded, encoding: .utf8)!)
'''
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); (root/'main.swift').write_text(harness)
            built = subprocess.run(['swiftc','-module-cache-path',str(root/'cache'),
                        str(ROOT/'Sources/UpdatePolicy.swift'),str(root/'main.swift'),'-o',str(root/'contract')],
                        capture_output=True,text=True,timeout=120)
            self.assertEqual(built.returncode,0,built.stderr)
            result = subprocess.run([str(root/'contract')],capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout), {arch:{'compatibility':contract['compatibility'],
                             'feedPath':contract['prefix']+'appcast.xml'}
                             for arch,contract in prepare.contracts.CONTRACTS.items()})


    def test_imported_version_cannot_be_delivered_from_public_source(self):
        with self.assertRaisesRegex(prepare.policy.PublishError, 'source import'):
            prepare.validate_release(dict(self.release, tag_name='v1.8.5-beta.1'), self.commit, [self.run])

    def test_exact_main_release(self): prepare.validate_release(self.release,self.commit,[self.run])
    def test_draft_stable_or_wrong_tag_rejected(self):
        for key,value in [('draft',True),('prerelease',False),('tag_name','v1.5.6'),('target_commitish','b'*40)]:
            with self.subTest(key=key),self.assertRaises(prepare.policy.PublishError):
                prepare.validate_release(dict(self.release,**{key:value}),self.commit,[self.run])
    def test_missing_stale_or_unsuccessful_ci_rejected(self):
        for key,value in [('head_sha','b'*40),('event','pull_request'),('head_branch','topic'),('conclusion','failure'),('status','in_progress')]:
            with self.subTest(key=key),self.assertRaises(prepare.policy.PublishError):
                prepare.validate_release(self.release,self.commit,[dict(self.run,**{key:value})])
        with self.assertRaises(prepare.policy.PublishError): prepare.validate_release(self.release,self.commit,[])
    def test_latest_retry_blocks_older_success(self):
        with self.assertRaises(prepare.policy.PublishError):
            prepare.validate_release(self.release,self.commit,[self.run,dict(self.run,run_attempt=2,conclusion='failure')])

class ProvenanceGate(unittest.TestCase):
    def test_preparation_rechecks_remote_provenance_and_exact_body(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        commit='a'*40
        args=SimpleNamespace(repository=prepare.policy.REPOSITORY,commit=commit,base='b'*40,
            run_id=12,run_attempt=2,artifact_id=34,artifact_digest='c'*64)
        evidence={'ci_attempt':1,'pull_request':5}
        package={'hashes':{'release.json':'d'*64},'sizes':{'release.json':17},'notes':'Synthetic beta notes'}
        body=prepare.policy.release_body(args,package,evidence)
        class Client:
            def api(self,method,path):
                if '/actions/runs/' in path:return {'run_attempt':2}
                return {'parents':[{'sha':'b'*40}]}
        with patch.object(prepare.policy,'verify_remote',return_value=evidence) as verify:
            result,_=prepare.release_provenance(Client(),{'body':body},commit,package)
            self.assertEqual(vars(result),vars(args))
            verify.assert_called_once()
            for altered in (body+'altered',body.replace('"commit": "'+'a'*40,'"commit": "'+'e'*40),body+body):
                with self.assertRaises(prepare.policy.PublishError):
                    prepare.release_provenance(Client(),{'body':altered},commit,package)
        with patch.object(prepare.policy,'verify_remote',side_effect=prepare.policy.PublishError('Failed CI')):
            with self.assertRaises(prepare.policy.PublishError):
                prepare.release_provenance(Client(),{'body':body},commit,package)


class FeedGate(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        archive=Path(self.temp.name)/'Internal-Display-1.5.6-beta-build-19.zip';archive.write_bytes(b'synthetic archive')
        info={'CFBundleVersion':'19','CFBundleShortVersionString':'1.5.6','LSMinimumSystemVersion':'26.0'}
        self.notes = '## [1.5.6] — build 19\n\n### Fixed\n- Restore the panel safely & preserve settings.\n  Keep the existing shortcut.\n'
        self.feed=prepare.feed(archive,info,base64.b64encode(b's'*64).decode(),'https://updates.example.test', self.notes)
        self.data={'schema':1,'commit':'a'*40,'tag':'v1.5.6-beta.1','build':19,'version':'1.5.6','archive':archive.name,
                   'sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'feed_sha256':hashlib.sha256(self.feed).hexdigest(),
                   'origin':'https://updates.example.test','compatibility':prepare.COMPATIBILITY}
    def test_feed_contains_target_release_notes_as_safe_inline_html(self):
        import xml.etree.ElementTree as ET
        description = ET.fromstring(self.feed).find('./channel/item/description')
        self.assertEqual(description.attrib['{' + prepare.NS + '}descriptionFormat'], 'html')
        self.assertIn('<h2>[1.5.6] — build 19</h2>', description.text)
        self.assertIn('<h3>Fixed</h3>', description.text)
        self.assertIn('Restore the panel safely &amp; preserve settings. Keep the existing shortcut.', description.text)
        self.assertNotIn('Free Beta update.', description.text)
        hostile = self.notes + '- <script>alert(1)</script> <img src="https://example.test/pixel">\n'
        rendered = prepare.release_notes_html(hostile, {'CFBundleShortVersionString':'1.5.6','CFBundleVersion':'19'})
        self.assertNotIn('<script>', rendered)
        self.assertNotIn('<img', rendered)
        self.assertIn('&lt;script&gt;', rendered)

    def test_missing_or_wrong_version_notes_block_feed_creation(self):
        info = {'CFBundleShortVersionString':'1.5.6','CFBundleVersion':'19'}
        for notes in ('', '## [1.5.6] — build 19', self.notes.replace('1.5.6', '1.5.5'), self.notes.replace('build 19','build 18')):
            with self.subTest(notes=notes), self.assertRaises(prepare.policy.PublishError):
                prepare.release_notes_html(notes, info)

    def test_matching_manifest_and_feed(self): promote.validate(self.data,self.feed,{'build':18})
    def test_rollback_and_replacement_rejected(self):
        for build in (19,20):
            with self.assertRaises(ValueError):promote.validate(self.data,self.feed,{'build':build})
    def test_tampering_and_cross_host_rejected(self):
        with self.assertRaises(ValueError):promote.validate(self.data,self.feed+b'altered')
        data=dict(self.data,origin='https://elsewhere.example.test')
        with self.assertRaises(ValueError):promote.validate(data,self.feed)
    def test_stable_or_incompatible_feed_rejected_even_with_updated_hash(self):
        for old,new in [(b'>beta<',b'>stable<'),(prepare.COMPATIBILITY.encode(),b'unknown')]:
            altered=self.feed.replace(old,new);data=dict(self.data,feed_sha256=hashlib.sha256(altered).hexdigest())
            with self.assertRaises(ValueError):promote.validate(data,altered)
    def test_invalid_archive_and_metadata(self):
        for key,value in [('archive','../private.zip'),('commit','main'),('origin','http://example.test'),('build',True),('schema',2)]:
            with self.subTest(key=key),self.assertRaises(ValueError):promote.validate(dict(self.data,**{key:value}),self.feed)

class SiteMergeGate(unittest.TestCase):
    def test_only_exact_successful_head_can_merge(self):
        from unittest.mock import patch
        merge=module('merge_site_update','scripts/merge-site-update.py')
        for failure in (None,'base','head','failed','pending','binding','extra-check'):
            with self.subTest(failure=failure):
                writes=[];calls=0
                pr={'number':3,'head':{'sha':'a'*40},'base':{'sha':'b'*40},'state':'open'}
                def api(path,method='GET',body=None):
                    nonlocal calls
                    if method=='PUT':writes.append(body);return {'merged':True}
                    if '/pulls?' in path:return [copy.deepcopy(pr)]
                    if path.endswith('/pulls/3'):
                        value=copy.deepcopy(pr);calls+=1
                        if failure=='head':value['head']['sha']='c'*40
                        return value
                    if path.endswith('/git/ref/heads/main'):return {'object':{'sha':('c' if failure=='base' else 'b')*40}}
                    if '/actions/workflows/' in path:
                        binding={'number':3,'head':{'sha':'a'*40},'base':{'sha':('c' if failure=='binding' else 'b')*40}}
                        return {'workflow_runs':[{'id':1,'status':'in_progress' if failure=='pending' else 'completed',
                                                  'conclusion':'failure' if failure=='failed' else 'success','pull_requests':[binding]}]}
                    if '/check-runs?' in path:return {'check_runs':[{'name':'site-ci','status':'completed','conclusion':'failure' if failure=='extra-check' else 'success'}]}
                    if path.endswith('/status'):return {'statuses':[]}
                    raise AssertionError('Unexpected synthetic request')
                with patch.object(merge,'api',api),patch.object(merge.sys,'argv',['merge','19']),patch.object(merge.time,'sleep'):
                    if failure:
                        with self.assertRaises(ValueError):merge.main()
                        self.assertEqual(writes,[])
                    else:
                        merge.main();self.assertEqual(writes,[{'sha':'a'*40,'merge_method':'squash'}])

class DualArchitectureGate(unittest.TestCase):
    def setUp(self):
        import json
        self.json = json
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name); self.source = self.root/'source'; self.source.mkdir()
        self.stage = module('pages_stage', 'scripts/stage-pages-update.py')
        self.hosted = {}
        self.packages = {}
        for arch in ('arm64', 'x86_64'):
            self.packages[arch] = self.make_package(arch, self.source/arch)

    def make_package(self, arch, destination, build=38, version='1.8.3'):
        destination.mkdir()
        contract = prepare.contracts.contract_for(arch)
        archive = destination/f'Internal-Display-{version}-beta-build-{build}{contract["suffix"]}.zip'
        archive.write_bytes(('archive-' + arch + '-' + str(build)).encode())
        info = {'CFBundleVersion':str(build), 'CFBundleShortVersionString':version,
                'LSMinimumSystemVersion':contract['minimum']}
        feed = prepare.feed(archive, info, base64.b64encode(b's'*64).decode(),
                            prepare.contracts.ORIGIN, f'## [{version}] — build {build}\n\n### Fixed\n- Safe beta updates.\n', arch)
        data = {'schema':1, 'commit':'a'*40, 'tag':f'v{version}-beta.1', 'build':build,
                'version':version, 'archive':archive.name, 'sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),
                'feed_sha256':hashlib.sha256(feed).hexdigest(), 'origin':prepare.contracts.ORIGIN,
                'compatibility':contract['compatibility']}
        (destination/'appcast.xml').write_bytes(feed)
        (destination/'update.json').write_text(self.json.dumps(data))
        return data

    def prior(self, arch, build=37):
        folder = self.root/('old-' + arch)
        data = self.make_package(arch, folder, build=build, version='1.8.2')
        prefix = prepare.contracts.ORIGIN + prepare.contracts.contract_for(arch)['prefix']
        self.hosted[prefix+'catalog.json'] = self.json.dumps({'build':build, 'archives':{data['archive']:data['sha256']}}).encode()
        self.hosted[prefix+'appcast.xml'] = (folder/'appcast.xml').read_bytes()
        self.hosted[prefix+data['archive']] = (folder/data['archive']).read_bytes()
        return data

    def reader(self, url, limit, missing=False):
        if url not in self.hosted:
            if missing: return None
            raise ValueError('Synthetic missing hosted file')
        value = self.hosted[url]
        if len(value)>limit: raise ValueError('Synthetic oversized file')
        return value

    def test_architecture_feed_contract_and_bundle_override(self):
        source = {'CFBundleVersion':'38', 'CFBundleShortVersionString':'1.8.3',
                  'LSMinimumSystemVersion':'26.0', 'SUFeedURL':prepare.contracts.ORIGIN+'/updates/beta/appcast.xml',
                  'IDUpdateDistributionReady':True, 'CFBundleIdentifier':'synthetic.test'}
        intel = prepare.contracts.expected_info(source, 'x86_64')
        self.assertEqual(intel['LSMinimumSystemVersion'], '12.0')
        self.assertEqual(intel['SUFeedURL'], prepare.contracts.ORIGIN+'/updates/beta/intel/appcast.xml')
        self.assertEqual(source, prepare.contracts.expected_info(source, 'arm64'))
        for arch, data in self.packages.items():
            feed = (self.source/arch/'appcast.xml').read_bytes()
            promote.validate(data, feed)
            opposite = 'x86_64' if arch=='arm64' else 'arm64'
            with self.assertRaises(ValueError):
                self.stage.load_package(self.source/arch, opposite)
            changed = dict(data, compatibility=prepare.contracts.contract_for(opposite)['compatibility'])
            with self.assertRaises(ValueError): promote.validate(changed, feed)
            altered = feed.replace(b'/updates/beta/intel/', b'/updates/beta/') if arch=='x86_64' else feed.replace(b'/updates/beta/', b'/updates/beta/intel/')
            with self.assertRaises(ValueError): promote.validate(dict(data, feed_sha256=hashlib.sha256(altered).hexdigest()), altered)
        feed = (self.source/'x86_64/appcast.xml').read_bytes()
        altered = feed.replace(b'>12.0<', b'>10.15.7<')
        with self.assertRaises(ValueError):
            promote.validate(dict(self.packages['x86_64'], feed_sha256=hashlib.sha256(altered).hexdigest()), altered)

    def test_bundle_must_match_architecture_metadata_and_executables(self):
        import plistlib
        from unittest.mock import patch
        app = self.root/'test.app'; (app/'Contents').mkdir(parents=True)
        source = {'CFBundleVersion':'38', 'CFBundleShortVersionString':'1.8.3', 'LSMinimumSystemVersion':'26.0'}
        info = prepare.contracts.expected_info(source, 'x86_64')
        (app/'Contents/Info.plist').write_bytes(plistlib.dumps(info))
        calls = []
        def run(args):
            calls.append(args)
            return b'x86_64\n' if args[0]=='lipo' else b''
        with patch.object(prepare,'run',side_effect=run):
            self.assertEqual(prepare.validate_bundle(app, source, 'x86_64'), info)
        self.assertEqual(len([c for c in calls if c[0]=='lipo']),3)
        with patch.object(prepare,'run',return_value=b'arm64\n'), self.assertRaises(prepare.policy.PublishError):
            prepare.validate_bundle(app, source, 'x86_64')
        (app/'Contents/Info.plist').write_bytes(plistlib.dumps(prepare.contracts.expected_info(source,'arm64')))
        with patch.object(prepare,'run') as run, self.assertRaises(prepare.policy.PublishError):
            prepare.validate_bundle(app, source, 'x86_64')
        run.assert_not_called()

    def test_bootstrap_intel_preserves_existing_arm_history_and_urls(self):
        old = self.prior('arm64')
        out = self.root/'out'; self.stage.stage(self.source, out, self.reader)
        self.assertEqual((out/'updates/beta'/old['archive']).read_bytes(),
                         self.hosted[prepare.contracts.ORIGIN+'/updates/beta/'+old['archive']])
        for arch, data in self.packages.items():
            prefix = prepare.contracts.contract_for(arch)['prefix'].strip('/')
            self.assertTrue((out/prefix/'appcast.xml').is_file())
            self.assertEqual((out/prefix/data['archive']).read_bytes(), (self.source/arch/data['archive']).read_bytes())
        self.assertIn('/updates/beta/intel/*.xml', (out/'_headers').read_text())

    def test_retains_both_histories_in_one_publication(self):
        old = {arch:self.prior(arch) for arch in self.packages}
        out = self.root/'out'; self.stage.stage(self.source,out,self.reader)
        for arch in self.packages:
            prefix = prepare.contracts.contract_for(arch)['prefix'].strip('/')
            catalog = self.json.loads((out/prefix/'catalog.json').read_text())
            self.assertEqual(set(catalog['archives']), {old[arch]['archive'], self.packages[arch]['archive']})
            self.assertEqual(catalog['build'],38)

    def test_missing_or_mismatched_architecture_pair_fails(self):
        import shutil
        data = self.packages['x86_64']
        (self.source/'x86_64/update.json').write_text(self.json.dumps(dict(data,commit='b'*40)))
        with self.assertRaises(ValueError): self.stage.stage(self.source,self.root/'mismatch',self.reader)
        shutil.rmtree(self.source/'x86_64')
        with self.assertRaises(ValueError): self.stage.stage(self.source,self.root/'missing',self.reader)

    def test_missing_catalog_feed_and_host_failure_are_not_bootstrap(self):
        prefix = prepare.contracts.ORIGIN+'/updates/beta/intel/'
        self.hosted[prefix+'appcast.xml'] = (self.source/'x86_64/appcast.xml').read_bytes()
        with self.assertRaises(ValueError): self.stage.stage(self.source,self.root/'missing-catalog',self.reader)
        self.hosted.clear(); self.prior('x86_64'); del self.hosted[prefix+'appcast.xml']
        with self.assertRaises(ValueError): self.stage.stage(self.source,self.root/'missing-feed',self.reader)
        def unavailable(*args, **kwargs): raise ValueError('Synthetic hosting unavailable')
        with self.assertRaises(ValueError): self.stage.stage(self.source,self.root/'outage',unavailable)

    def test_rollback_same_build_replacement_and_archive_tampering_fail(self):
        old = self.prior('x86_64')
        prefix = prepare.contracts.ORIGIN+'/updates/beta/intel/'
        catalog = self.json.loads(self.hosted[prefix+'catalog.json'])
        for build in (38,39):
            catalog['build']=build; self.hosted[prefix+'catalog.json']=self.json.dumps(catalog).encode()
            with self.assertRaises(ValueError): self.stage.stage(self.source,self.root/f'bad-{build}',self.reader)
        catalog['build']=37; self.hosted[prefix+'catalog.json']=self.json.dumps(catalog).encode()
        self.hosted[prefix+old['archive']]=b'tampered'
        with self.assertRaises(ValueError): self.stage.stage(self.source,self.root/'bad-archive',self.reader)

    def test_immutable_archive_collision_fails(self):
        self.prior('arm64')
        prefix = prepare.contracts.ORIGIN+'/updates/beta/'
        catalog = self.json.loads(self.hosted[prefix+'catalog.json'])
        catalog['archives'][self.packages['arm64']['archive']]='f'*64
        self.hosted[prefix+'catalog.json']=self.json.dumps(catalog).encode()
        with self.assertRaises(ValueError): self.stage.stage(self.source,self.root/'collision',self.reader)

    def test_exact_rerun_preserves_existing_bytes(self):
        out = self.root/'first'; self.stage.stage(self.source,out,self.reader)
        for path in out.rglob('*'):
            if path.is_file(): self.hosted[prepare.contracts.ORIGIN+'/'+path.relative_to(out).as_posix()]=path.read_bytes()
        again = self.root/'again'; self.stage.stage(self.source,again,self.reader)
        for path in out.rglob('*'):
            if path.is_file(): self.assertEqual(path.read_bytes(),(again/path.relative_to(out)).read_bytes())

    def test_incomplete_oversized_or_tampered_package_blocks_both(self):
        path = self.source/'x86_64'/self.packages['x86_64']['archive']
        original = path.read_bytes(); path.write_bytes(b'tampered')
        with self.assertRaises(ValueError): self.stage.stage(self.source,self.root/'tampered',self.reader)
        self.assertFalse((self.root/'tampered').exists())
        path.write_bytes(original)
        metadata = self.source/'x86_64/update.json'
        original_metadata = metadata.read_bytes(); metadata.write_bytes(b' '*16385)
        with self.assertRaises(ValueError): self.stage.stage(self.source,self.root/'oversized',self.reader)
        metadata.write_bytes(original_metadata)
        path.unlink()
        with self.assertRaises(ValueError): self.stage.stage(self.source,self.root/'incomplete',self.reader)

    def test_catalog_rejects_paths_architecture_confusion_and_unbounded_shapes(self):
        for catalog in ({'build':True,'archives':{}},{'build':1,'archives':{'../secret':'a'*64}}, {'build':1,'archives':{}}):
            with self.assertRaises(ValueError): self.stage.validate_catalog(catalog)
        for arch in self.packages:
            other = 'x86_64' if arch=='arm64' else 'arm64'
            catalog = {'build':38,'archives':{self.packages[other]['archive']:'a'*64}}
            with self.assertRaises(ValueError): self.stage.validate_catalog(catalog,arch)
