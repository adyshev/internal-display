"""Exercise the release-only delivery gate without GitHub or signing secrets."""
import os
from pathlib import Path
import subprocess
import tempfile
import textwrap
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ReleaseWorkflow(unittest.TestCase):
    def test_public_pr_validation_is_hosted_and_unprivileged(self):
        workflow = (ROOT / '.github/workflows/app-ci.yml').read_text()
        validation = workflow.split('  beta-release:', 1)[0]
        self.assertIn('  pull_request:', validation)
        self.assertNotIn('pull_request_target', validation)
        self.assertNotIn('head.repo.full_name == github.repository', validation)
        self.assertNotIn('self-hosted', validation)
        self.assertNotIn('secrets.', validation)
        self.assertNotIn('report-infra-ci', validation)
        self.assertNotIn('lambda-smoke', validation)
        self.assertIn('permissions:\n  contents: read', validation)
        for path in [*(ROOT / '.github/workflows').glob('*.yml'), ROOT / 'deployment/site-update-ci.yml']:
            runners = [line.strip() for line in path.read_text().splitlines() if 'runs-on:' in line]
            self.assertTrue(runners)
            self.assertTrue(all(line == 'runs-on: macos-26-intel' for line in runners))

    def test_delivery_requires_explicit_credential_migration(self):
        workflow = (ROOT / '.github/workflows/beta-delivery.yml').read_text()
        gate = workflow.split('  release-gate:', 1)[1].split('    runs-on:', 1)[0]
        self.assertIn("github.repository == 'adyshev/internal-display'", gate)
        self.assertIn("vars.BETA_CREDENTIALS_MIGRATED == 'true'", gate)
        self.assertIn("vars.BETA_DELIVERY_ENABLED == 'true'", gate)

    def test_ordinary_ci_does_not_package_or_publish(self):
        workflow = (ROOT / '.github/workflows/app-ci.yml').read_text()
        for name in ('Build once and verify the versioned DMG', 'Retain the exact verified release files'):
            step = workflow.split('- name: ' + name, 1)[1].split('\n      - name:', 1)[0]
            self.assertIn("if: steps.version.outputs.release == 'true'", step)
        self.assertIn("&& needs.app-ci.outputs.release == 'true'", workflow)
        self.assertIn("if: steps.version.outputs.release != 'true'", workflow)

    def test_delivery_requires_successful_publication_and_api_errors_fail_closed(self):
        workflow = (ROOT / '.github/workflows/beta-delivery.yml').read_text()
        gate = workflow.split('      - id: gate\n', 1)[1].split('  prepare:', 1)[0]
        command = textwrap.dedent(gate.split('        run: |\n', 1)[1])
        self.assertIn("if: needs.release-gate.outputs.published == 'true'", workflow)
        self.assertIn('.name == "Publish beta release" and .conclusion == "success"', command)
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            fake = folder / 'gh'
            fake.write_text('#!/bin/sh\nif [ "$FAKE_RESULT" = error ]; then exit 1; fi\nprintf "%s\\n" "$FAKE_RESULT"\n')
            fake.chmod(0o755)
            for result, expected in [('0', 'false'), ('1', 'true'), ('2', 'false'), ('error', None)]:
                with self.subTest(result=result):
                    output = folder / 'output'
                    output.write_text('')
                    env = dict(os.environ, PATH=str(folder)+os.pathsep+os.environ['PATH'],
                               GITHUB_OUTPUT=str(output), EVENT_NAME='workflow_run', RUN_ID='1',
                               GITHUB_REPOSITORY='example/test', FAKE_RESULT=result)
                    run = subprocess.run(['bash', '-eo', 'pipefail', '-c', command], env=env, capture_output=True)
                    if expected is None:
                        self.assertNotEqual(run.returncode, 0)
                        self.assertEqual(output.read_text(), '')
                    else:
                        self.assertEqual(run.returncode, 0)
                        self.assertEqual(output.read_text(), f'published={expected}\n')


if __name__ == '__main__':
    unittest.main()
