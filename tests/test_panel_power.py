"""Run the real panel session state machine against fake hardware callbacks."""
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(sys.platform == 'darwin' and shutil.which('xcrun'), 'macOS compiler required')
class PanelPowerSession(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix='panel-session-fake-')
        folder = Path(cls.temporary.name)
        cls.executable = folder / 'panel-fake'
        source = folder / 'panel-fake.c'
        source.write_text(r'''
#define main unusedHardwareMain
#include "PanelPower.c"
#undef main
#include <assert.h>

typedef struct { const char *mode; unsigned ready, identities, external, off, on; } Fake;
static bool mode(Fake *fake, const char *value) { return strcmp(fake->mode, value) == 0; }
static bool ready(void *context, bool allowNoExternal) {
    Fake *fake = context;
    ++fake->ready;
    if (mode(fake, "slow-desktop") && fake->ready == 2) usleep(350000);
    if (mode(fake, "headless") || mode(fake, "headless-attach") || mode(fake, "headless-query-error")) return allowNoExternal;
    if (mode(fake, "lost-before-command") && fake->ready == 2) return allowNoExternal;
    return !mode(fake, "ineligible");
}
static int external(void *context) {
    Fake *fake = context;
    ++fake->external;
    if (mode(fake, "headless") || mode(fake, "lost-before-command") || mode(fake, "lost-during-identity")) return 0;
    if (mode(fake, "headless-query-error")) {
        if (fake->external == 1) return 0;
        fputs("EXTERNAL QUERY FAILED\n", stderr);
        return -1;
    }
    if (mode(fake, "headless-attach")) {
        if (fake->external == 3) { fputs("EXTERNAL ATTACHED\n", stderr); return 1; }
        if (fake->external > 3) fputs("EXTERNAL LOST\n", stderr);
        return 0;
    }
    if (mode(fake, "external-lost") && fake->external >= 2) {
        fputs("EXTERNAL LOST\n", stderr);
        return 0;
    }
    return 1;
}
static bool identity(void *context) {
    Fake *fake = context;
    ++fake->identities;
    fprintf(stderr, "IDENTITY %u\n", fake->identities);
    if ((mode(fake, "slow-identity") || mode(fake, "signal-during-identity")) && fake->identities == 1) {
        fputs("IDENTITY WAIT\n", stderr);
        fflush(stderr);
        usleep(350000);
    }
    return !mode(fake, "identity-refused") && !(mode(fake, "identity-lost") && fake->off);
}
static bool power(void *context, uint32_t requested) {
    Fake *fake = context;
    fprintf(stderr, "POWER %u\n", requested);
    if (requested == 0) { ++fake->off; return !mode(fake, "off-failure"); }
    ++fake->on;
    return !mode(fake, "on-failure") && (!mode(fake, "on-delayed") || fake->on == 3);
}
int main(int argc, char **argv) {
    installSignals();
    Fake fake = {.mode = argc > 1 ? argv[1] : "normal"};
    const PanelOperations operations = {ready, external, identity, power};
    SessionTiming timing = {0.25, 0.25, 0.05, 10, 1000};
    // Positive renewal tests must tolerate scheduling delays on shared CI.
    // Expiry tests retain the short lease; production timing is never changed.
    if (argc == 4) {
        assert(strcmp(argv[3], "renewal") == 0);
        timing.leaseSeconds = 2;
    }
    assert(productionTiming.commandSeconds == 3 && productionTiming.leaseSeconds == 10);
    assert(productionTiming.externalCheckSeconds <= 1);
    if (mode(&fake, "parse")) {
        uint64_t identifier = 0;
        assert(parseRegistryID("4294967297", &identifier) && identifier == 4294967297ULL);
        const char *invalid[] = {"", "0", "-1", "+1", " 1", "1x", "18446744073709551616"};
        for (unsigned i = 0; i < sizeof(invalid) / sizeof(*invalid); ++i) assert(!parseRegistryID(invalid[i], &identifier));
        assert(!guardedPower(&fake, &operations, 2) && fake.identities == 0);
        CommandOptions options;
        char *defaultCheck[] = {"PanelPower"};
        assert(parseOptions(1, defaultCheck, &options) && options.mode == ModeCheck && !options.allowNoExternal);
        char *allowedCheck[] = {"PanelPower", "--check", "--allow-no-external"};
        assert(parseOptions(3, allowedCheck, &options) && options.mode == ModeCheck && options.allowNoExternal);
        assert(parseOptions(2, allowedCheck, &options) && !options.allowNoExternal);
        char *allowedSession[] = {"PanelPower", "--session", "37", "--allow-no-external"};
        assert(parseOptions(4, allowedSession, &options) && options.mode == ModeSession && options.allowNoExternal && options.registryID == 37);
        assert(parseOptions(3, allowedSession, &options) && !options.allowNoExternal);
        char *recovery[] = {"PanelPower", "--restore", "37", "--allow-no-external"};
        assert(parseOptions(3, recovery, &options) && options.mode == ModeRestore && !options.allowNoExternal);
        assert(!parseOptions(4, recovery, &options));
        char *invalidCheck[] = {"PanelPower", "--check", "--allow-no-external=true"};
        assert(!parseOptions(3, invalidCheck, &options));
        char *flagOnly[] = {"PanelPower", "--allow-no-external"};
        assert(!parseOptions(2, flagOnly, &options));
        char *misordered[] = {"PanelPower", "--session", "--allow-no-external", "37"};
        assert(!parseOptions(4, misordered, &options));
        puts("PARSE OK");
        return 0;
    }
    if (mode(&fake, "restore-only")) return restorePanel(&fake, &operations, 1000) ? 0 : 3;
    int inputFD = STDIN_FILENO;
    if (mode(&fake, "buffered-eof")) {
        int pipeFDs[2];
        assert(pipe(pipeFDs) == 0);
        assert(write(pipeFDs[1], "0K", 2) == 2);
        close(pipeFDs[1]);
        inputFD = pipeFDs[0];
    }
    bool allowNoExternal = argc >= 3 && strcmp(argv[2], "allow") == 0;
    return runPanelSession(&fake, &operations, &timing, inputFD, STDOUT_FILENO, allowNoExternal);
}
''')
        build = subprocess.run([
            'xcrun', 'clang', '-std=c11', '-Wall', '-Wextra', '-framework', 'CoreFoundation',
            '-framework', 'CoreGraphics', '-framework', 'IOKit', '-I', str(ROOT / 'Sources'),
            str(source), '-o', str(cls.executable)
        ], capture_output=True, text=True, timeout=60)
        if build.returncode:
            cls.temporary.cleanup()
            raise AssertionError(build.stderr)

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def child(self, mode='normal', ready=True, allow_no_external=False, renewal=False):
        arguments = [str(self.executable), mode]
        if allow_no_external or renewal:
            arguments.append('allow' if allow_no_external else 'strict')
        if renewal:
            arguments.append('renewal')
        child = subprocess.Popen(arguments, stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
        self.addCleanup(self.cleanup, child)
        if ready:
            self.assertEqual(self.line(child), b'READY\n')
        return child

    @staticmethod
    def cleanup(child):
        if not child.stdin.closed:
            child.stdin.close()
        try:
            child.wait(timeout=2)
        except subprocess.TimeoutExpired:
            child.kill()  # Fake callbacks only; never a real hardware helper.
            child.wait()
        child.stdout.close()
        child.stderr.close()

    def line(self, child):
        self.assertTrue(select.select([child.stdout], [], [], 2)[0], 'Missing session response')
        return child.stdout.readline()

    def activate(self, child, expected=b'OFF 1\n'):
        child.stdin.write(b'0')
        self.assertEqual(self.line(child), expected)

    def finish(self, child, status=0, close=True):
        if close:
            child.stdin.close()
        self.assertEqual(child.wait(timeout=2), status)
        return child.stdout.read(), child.stderr.read()

    def renew_beyond_initial_lease(self, child, command):
        # The renewal fixture uses a two-second lease. Staying alive for three
        # seconds proves K extends it, with ample scheduling margin between K's.
        started = previous = time.monotonic()
        while time.monotonic() - started < 3:
            now = time.monotonic()
            self.assertIsNone(child.poll(),
                              f'Exited after {now - started:.3f}s; renewal gap {now - previous:.3f}s')
            child.stdin.write(command)
            previous = now
            time.sleep(0.05)
        self.assertIsNone(child.poll(), 'Exited before the renewal observation ended')

    def test_preparation_eof_cancel_and_buffered_eof_never_write(self):
        for mode, command in [('normal', b''), ('normal', b'x'), ('buffered-eof', b'')]:
            with self.subTest(mode=mode, command=command):
                child = self.child(mode)
                if command:
                    child.stdin.write(command)
                output, events = self.finish(child)
                self.assertEqual(output, b'')
                self.assertNotIn(b'POWER', events)

    def test_preparation_timeout_and_ineligible_desktop_never_write(self):
        for mode, expect_ready in [('normal', True), ('ineligible', False)]:
            with self.subTest(mode=mode):
                child = self.child(mode, ready=expect_ready)
                output, events = self.finish(child, status=2, close=False)
                self.assertEqual(output, b'')
                self.assertNotIn(b'POWER', events)

    def test_active_eof_restores_once_and_revalidates_identity(self):
        child = self.child()
        self.activate(child)
        output, events = self.finish(child)
        self.assertEqual(output, b'RESTORED 1\n')
        self.assertEqual(events, b'IDENTITY 1\nPOWER 0\nIDENTITY 2\nPOWER 1\n')

    def test_unrenewed_lease_expires(self):
        child = self.child()
        self.activate(child)
        output, events = self.finish(child, close=False)
        self.assertEqual(output, b'RESTORED 1\n')
        self.assertEqual(events.count(b'POWER 0'), 1)
        self.assertEqual(events.count(b'POWER 1'), 1)

    def test_keepalives_extend_lease_without_repeating_off(self):
        child = self.child(renewal=True)
        self.activate(child)
        self.renew_beyond_initial_lease(child, b'KK')
        output, events = self.finish(child)
        self.assertEqual(output, b'RESTORED 1\n')
        self.assertEqual(events.count(b'POWER 0'), 1)
        self.assertEqual(events.count(b'POWER 1'), 1)

    def test_unexpected_active_input_cancels_including_repeated_off(self):
        for command in (b'0', b'KKxK'):
            with self.subTest(command=command):
                child = self.child()
                self.activate(child)
                child.stdin.write(command)
                output, events = self.finish(child, close=False)
                self.assertEqual(output, b'RESTORED 1\n')
                self.assertEqual(events.count(b'POWER 0'), 1)

    def test_external_disconnect_independently_restores(self):
        for allowed in (False, True):
            with self.subTest(allow_no_external=allowed):
                child = self.child('external-lost', allow_no_external=allowed)
                self.activate(child)
                output, events = self.finish(child, close=False)
                self.assertEqual(output, b'RESTORED 1\n')
                self.assertIn(b'EXTERNAL LOST\n', events)
                self.assertEqual(events.count(b'POWER 1'), 1)

    def test_headless_requires_explicit_opt_in_and_keeps_initial_guards(self):
        for mode, allowed in [('headless', False), ('ineligible', True)]:
            with self.subTest(mode=mode, allow_no_external=allowed):
                child = self.child(mode, ready=False, allow_no_external=allowed)
                output, events = self.finish(child, status=2, close=False)
                self.assertEqual(output, b'')
                self.assertNotIn(b'POWER', events)

    def test_opt_in_headless_holds_with_leases_then_restores_on_eof(self):
        child = self.child('headless', allow_no_external=True, renewal=True)
        self.activate(child)
        self.renew_beyond_initial_lease(child, b'K')
        output, events = self.finish(child)
        self.assertEqual(output, b'RESTORED 1\n')
        self.assertEqual(events.count(b'POWER 0'), 1)
        self.assertEqual(events.count(b'POWER 1'), 1)

    def test_opt_in_headless_still_expires_or_handles_signal(self):
        for sent_signal in (None, signal.SIGTERM):
            with self.subTest(sent_signal=sent_signal):
                child = self.child('headless', allow_no_external=True)
                self.activate(child)
                if sent_signal:
                    child.send_signal(sent_signal)
                output, events = self.finish(child, close=False)
                self.assertEqual(output, b'RESTORED 1\n')
                self.assertEqual(events.count(b'POWER 1'), 1)

    def test_headless_attach_then_detach_restores(self):
        child = self.child('headless-attach', allow_no_external=True)
        self.activate(child)
        output, events = self.finish(child, close=False)
        self.assertEqual(output, b'RESTORED 1\n')
        self.assertIn(b'EXTERNAL ATTACHED\nEXTERNAL LOST\n', events)
        self.assertEqual(events.count(b'POWER 1'), 1)

    def test_headless_query_failure_is_not_treated_as_permitted_absence(self):
        child = self.child('headless-query-error', allow_no_external=True)
        self.activate(child)
        output, events = self.finish(child, close=False)
        self.assertEqual(output, b'RESTORED 1\n')
        self.assertIn(b'EXTERNAL QUERY FAILED\n', events)
        self.assertEqual(events.count(b'POWER 1'), 1)

    def test_external_loss_before_off_is_allowed_only_with_explicit_flag(self):
        for mode in ('lost-before-command', 'lost-during-identity'):
            with self.subTest(mode=mode):
                child = self.child(mode)
                child.stdin.write(b'0')
                output, events = self.finish(child, status=2 if mode == 'lost-before-command' else 3, close=False)
                self.assertNotIn(b'POWER 0', events)
                # This asserts continued operation, not lease expiry; tolerate CI scheduling.
                child = self.child(mode, allow_no_external=True, renewal=True)
                self.activate(child)
                time.sleep(0.1)
                self.assertIsNone(child.poll())
                output, events = self.finish(child)
                self.assertEqual(output, b'RESTORED 1\n')
                self.assertEqual(events.count(b'POWER 0'), 1)

    def test_signals_restore_an_active_session(self):
        for sent_signal in (signal.SIGINT, signal.SIGTERM):
            with self.subTest(sent_signal=sent_signal):
                child = self.child()
                self.activate(child)
                child.send_signal(sent_signal)
                output, events = self.finish(child, close=False)
                self.assertEqual(output, b'RESTORED 1\n')
                self.assertEqual(events.count(b'POWER 1'), 1)

    def test_failed_off_still_requests_on(self):
        child = self.child('off-failure')
        self.activate(child, expected=b'OFF 0\n')
        output, events = self.finish(child, status=3, close=False)
        self.assertEqual(output, b'RESTORED 1\n')
        self.assertEqual(events.count(b'POWER 0'), 1)
        self.assertEqual(events.count(b'POWER 1'), 1)

    def test_on_recovery_is_bounded_to_three_attempts(self):
        for mode, expected, status in [('on-failure', b'RESTORED 0\n', 3), ('on-delayed', b'RESTORED 1\n', 0)]:
            with self.subTest(mode=mode):
                child = self.child(mode)
                self.activate(child)
                output, events = self.finish(child, status=status)
                self.assertEqual(output, expected)
                self.assertEqual(events.count(b'POWER 1'), 3)
                self.assertEqual(events.count(b'IDENTITY'), 4)

    def test_identity_refusal_never_reaches_power_setter(self):
        child = self.child('identity-refused')
        self.activate(child, expected=b'OFF 0\n')
        output, events = self.finish(child, status=3, close=False)
        self.assertEqual(output, b'RESTORED 0\n')
        self.assertNotIn(b'POWER', events)
        self.assertEqual(events.count(b'IDENTITY'), 4)

    def test_changed_identity_is_not_used_for_restoration(self):
        child = self.child('identity-lost')
        self.activate(child)
        output, events = self.finish(child, status=3)
        self.assertEqual(output, b'RESTORED 0\n')
        self.assertNotIn(b'POWER 1', events)

    def test_slow_desktop_or_identity_cannot_issue_late_off(self):
        child = self.child('slow-desktop')
        child.stdin.write(b'0')
        output, events = self.finish(child, status=2, close=False)
        self.assertEqual(output, b'')
        self.assertNotIn(b'POWER', events)
        child = self.child('slow-identity')
        self.activate(child, expected=b'OFF 0\n')
        output, events = self.finish(child, status=3, close=False)
        self.assertEqual(output, b'RESTORED 1\n')
        self.assertNotIn(b'POWER 0', events)

    def test_interruption_during_identity_cannot_issue_late_off(self):
        child = self.child('signal-during-identity')
        child.stdin.write(b'0')
        self.assertTrue(select.select([child.stderr], [], [], 2)[0])
        self.assertEqual(child.stderr.readline(), b'IDENTITY 1\n')
        self.assertEqual(child.stderr.readline(), b'IDENTITY WAIT\n')
        child.send_signal(signal.SIGTERM)
        output, events = self.finish(child, status=3, close=False)
        self.assertEqual(output, b'OFF 0\nRESTORED 1\n')
        self.assertNotIn(b'POWER 0', events)
        self.assertIn(b'POWER 1', events)

    def test_closed_status_reader_does_not_interrupt_on_recovery(self):
        child = self.child()
        self.activate(child)
        child.stdout.close()
        child.stdin.close()
        self.assertEqual(child.wait(timeout=2), 3)
        self.assertIn(b'POWER 1', child.stderr.read())

    def test_registry_parser_and_on_only_recovery(self):
        result = subprocess.run([str(self.executable), 'parse'], capture_output=True, timeout=2)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, b'PARSE OK\n')
        result = subprocess.run([str(self.executable), 'restore-only'], capture_output=True, timeout=2)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, b'IDENTITY 1\nPOWER 1\n')


if __name__ == '__main__':
    unittest.main()
