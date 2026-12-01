"""Exercise the real keyboard session loop with fake clients; never touch hardware."""
import select
import signal
import time
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(sys.platform == 'darwin' and shutil.which('xcrun'), 'macOS compiler required')
class KeyboardBacklightSession(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix='keyboard-fake-test-')
        folder = Path(cls.temporary.name)
        cls.executable = folder / 'session-check'
        source = folder / 'session-check.m'
        source.write_text(r'''
#define main unusedHardwareMain
#include "KeyboardBacklight.m"
#undef main

@interface FakeKeyboard : NSObject
@property NSString *mode;
@property float level;
@property unsigned zeroWrites;
@property unsigned darkReads;
@property unsigned identityReads;
@property BOOL drifted;
@end
@implementation FakeKeyboard
- (BOOL)isKeyboardBuiltIn:(uint64_t)identifier {
    if ([self.mode isEqual:@"managed-slow-identity"] && ++_identityReads == 1) {
        puts("IDENTITY"); fflush(stdout); usleep(600000);
    }
    return identifier == 37 && ![self.mode isEqual:@"identity-lost"];
}
- (float)backlightLevelForKeyboard:(uint64_t)identifier {
    if (identifier != 37) abort();
    if ([self.mode isEqual:@"invalid-read"]) return NAN;
    if ([self.mode isEqual:@"drift"] && self.level == 0 && ++_darkReads == 2 && !self.drifted) {
        self.drifted = YES;
        self.level = 0.625;
        puts("DRIFT"); fflush(stdout);
    }
    return self.level;
}
- (BOOL)setProperty:(id)value withKey:(NSString *)key keyboardID:(uint64_t)identifier {
    if (identifier != 37 || ![key isEqual:@"KeyboardBacklightBrightness"]) abort();
    float level = [value floatValue];
    if (level == 0) {
        ++_zeroWrites;
        puts("ZERO"); fflush(stdout);
        if ([self.mode isEqual:@"reject"]) return NO;
        if (![self.mode isEqual:@"delayed"] || self.zeroWrites >= 3) self.level = 0;
        return YES;
    }
    printf("RESTORE %.9g\n", level); fflush(stdout);
    self.level = level;
    return ![self.mode isEqual:@"restore-reject"];
}
@end

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        InstallKeyboardSignals();
        if (argc == 4 && strcmp(argv[1], "parse") == 0) {
            uint64_t identifier = 0; float brightness = 0;
            BOOL ok = ParseKeyboardID(argv[2], &identifier) && ParseKeyboardBrightness(argv[3], &brightness);
            return ok ? 0 : 2;
        }
        FakeKeyboard *fake = [FakeKeyboard new];
        fake.mode = argc > 1 ? @(argv[1]) : @"normal";
        fake.level = 0.375;
        if (argc == 4 && strcmp(argv[1], "recovery-write") == 0) {
            uint64_t identifier = 0; float brightness = 0;
            BOOL ok = ParseKeyboardID(argv[2], &identifier) && ParseKeyboardBrightness(argv[3], &brightness);
            ok = ok && KeyboardWrite(fake, fake, identifier, brightness);
            printf("RESTORED %u\n", ok ? 1 : 0);
            return ok ? 0 : 3;
        }
        int inputFD = STDIN_FILENO;
        if ([fake.mode isEqual:@"closed-input"]) {
            int descriptors[2];
            if (pipe(descriptors) != 0) abort();
            if (write(descriptors[1], "0extra", 6) != 6) abort();
            close(descriptors[1]);
            inputFD = descriptors[0];
        }
        if ([fake.mode hasPrefix:@"managed"]) {
            KeyboardTiming timing = {0.4, 25};
            return RunKeyboardBacklightSessionWithOptions(fake, fake, 37, 0.375, inputFD, YES, &timing);
        }
        return RunKeyboardBacklightSession(fake, fake, 37, 0.375, inputFD);
    }
}
''')
        build = subprocess.run([
            'xcrun', 'clang', '-fobjc-arc', '-framework', 'Foundation',
            '-I', str(ROOT / 'Sources'), str(source), '-o', str(cls.executable)
        ], capture_output=True, text=True, timeout=60)
        if build.returncode:
            cls.temporary.cleanup()
            raise AssertionError(build.stderr)

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def start(self, mode='normal'):
        child = subprocess.Popen([str(self.executable), mode], stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
        self.addCleanup(self.cleanup_child, child)
        self.assertEqual(self.line(child), b'READY 37 0.375\n' if mode.startswith('managed') else b'READY\n')
        return child

    @staticmethod
    def cleanup_child(child):
        if not child.stdin.closed:
            child.stdin.close()
        try:
            child.wait(timeout=4)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
        child.stdout.close()
        child.stderr.close()

    def line(self, child):
        self.assertTrue(select.select([child.stdout], [], [], 4)[0], 'No helper response')
        return child.stdout.readline()

    def activate(self, child):
        child.stdin.write(b'0')

    def stop(self, child, expected=0):
        child.stdin.close()
        self.assertEqual(child.wait(timeout=4), expected)
        return child.stdout.read()

    def test_prepare_eof_and_invalid_command_do_not_write(self):
        for command in (b'', b'x'):
            with self.subTest(command=command):
                child = self.start()
                child.stdin.write(command)
                self.assertEqual(self.stop(child), b'')

    def test_later_wake_is_corrected_and_original_restored_once(self):
        child = self.start('drift')
        self.activate(child)
        self.assertEqual(self.line(child), b'ZERO\n')
        self.assertEqual(self.line(child), b'DRIFT\n')
        self.assertEqual(self.line(child), b'ZERO\n')
        self.assertFalse(select.select([child.stdout], [], [], 0.5)[0], 'Rewrites an already dark keyboard')
        self.assertEqual(self.stop(child), b'RESTORE 0.375\n')

    def test_delayed_application_is_allowed(self):
        child = self.start('delayed')
        self.activate(child)
        for _ in range(3):
            self.assertEqual(self.line(child), b'ZERO\n')
        self.assertFalse(select.select([child.stdout], [], [], 0.3)[0])
        self.assertIsNone(child.poll())
        self.assertEqual(self.stop(child), b'RESTORE 0.375\n')

    def test_persistent_failures_stop_and_restore_without_waiting_for_eof(self):
        for mode, zero_writes in [('reject', 10), ('invalid-read', 0)]:
            with self.subTest(mode=mode):
                child = self.start(mode)
                self.activate(child)
                self.assertEqual(child.wait(timeout=4), 3)
                self.assertEqual(child.stdout.read(), b'ZERO\n' * zero_writes + b'RESTORE 0.375\n')
                self.assertIn(b'could not be verified', child.stderr.read())

    def test_eof_has_priority_over_buffered_data_and_zero_correction(self):
        child = self.start('closed-input')
        self.assertEqual(child.wait(timeout=4), 0)
        self.assertEqual(child.stdout.read(), b'RESTORE 0.375\n')

    def test_restore_rejection_is_reported(self):
        child = self.start('restore-reject')
        self.activate(child)
        self.assertEqual(self.line(child), b'ZERO\n')
        self.assertEqual(self.stop(child, expected=3), b'RESTORE 0.375\n')
        self.assertIn(b'could not be verified', child.stderr.read())


    def test_managed_lease_expiry_restores_with_still_open_parent_pipe(self):
        child = self.start('managed')
        self.activate(child)
        self.assertEqual(self.line(child), b'ZERO\n')
        self.assertEqual(child.wait(timeout=2), 0)
        self.assertEqual(child.stdout.read(), b'RESTORE 0.375\nRESTORED 1\n')
        self.assertFalse(child.stdin.closed)

    def test_managed_keepalive_renews_without_repeated_zero(self):
        child = self.start('managed')
        self.activate(child)
        self.assertEqual(self.line(child), b'ZERO\n')
        for _ in range(4):
            time.sleep(0.15)
            child.stdin.write(b'KK')
            self.assertIsNone(child.poll())
        self.assertFalse(select.select([child.stdout], [], [], 0.1)[0])
        self.assertEqual(self.stop(child), b'RESTORE 0.375\nRESTORED 1\n')

    def test_invalid_active_input_cancels_even_when_coalesced_with_keepalive(self):
        for command in (b'0', b'KxK', b'K\n'):
            with self.subTest(command=command):
                child = self.start('managed')
                self.activate(child)
                self.assertEqual(self.line(child), b'ZERO\n')
                child.stdin.write(command)
                self.assertEqual(child.wait(timeout=2), 0)
                self.assertEqual(child.stdout.read(), b'RESTORE 0.375\nRESTORED 1\n')

    def test_signals_cancel_prepared_and_restore_active_sessions(self):
        for sig in (signal.SIGTERM, signal.SIGINT):
            with self.subTest(signal=sig, active=False):
                child = self.start('managed')
                child.send_signal(sig)
                self.assertEqual(child.wait(timeout=2), 0)
                self.assertEqual(child.stdout.read(), b'')
            with self.subTest(signal=sig, active=True):
                child = self.start('managed')
                self.activate(child)
                self.assertEqual(self.line(child), b'ZERO\n')
                child.send_signal(sig)
                self.assertEqual(child.wait(timeout=2), 0)
                self.assertEqual(child.stdout.read(), b'RESTORE 0.375\nRESTORED 1\n')

    def test_recovery_arguments_are_strict_and_bounded(self):
        for identifier, brightness, valid in (
            ('37', '0.375', True), ('0', '0', True), ('37', '1', True),
            ('-1', '0.5', False), ('37x', '0.5', False),
            ('18446744073709551616', '0.5', False), ('37', 'nan', False),
            ('37', 'inf', False), ('37', '-0.1', False), ('37', '1.1', False),
            ('37', '0.5x', False), ('37', ' 0.5', False),
        ):
            with self.subTest(identifier=identifier, brightness=brightness):
                result = subprocess.run([str(self.executable), 'parse', identifier, brightness],
                                        capture_output=True, timeout=2)
                self.assertEqual(result.returncode, 0 if valid else 2)



    def test_recovery_never_writes_to_an_external_identifier(self):
        for identifier, expected in [('37', b'RESTORE 0.375\nRESTORED 1\n'),
                                     ('38', b'RESTORED 0\n')]:
            with self.subTest(identifier=identifier):
                result = subprocess.run([str(self.executable), 'recovery-write', identifier, '0.375'],
                                        capture_output=True, timeout=2)
                self.assertEqual(result.returncode, 0 if identifier == '37' else 3)
                self.assertEqual(result.stdout, expected)

    def test_slow_identity_cannot_zero_after_expiry_signal_or_eof(self):
        for cancellation in ('expiry', 'signal', 'eof'):
            with self.subTest(cancellation=cancellation):
                child = self.start('managed-slow-identity')
                self.activate(child)
                self.assertEqual(self.line(child), b'IDENTITY\n')
                if cancellation == 'signal':
                    child.send_signal(signal.SIGTERM)
                elif cancellation == 'eof':
                    child.stdin.close()
                self.assertEqual(child.wait(timeout=2), 0)
                self.assertEqual(child.stdout.read(), b'RESTORE 0.375\nRESTORED 1\n')

    def test_lost_builtin_identity_prevents_all_writes(self):
        child = self.start('identity-lost')
        self.activate(child)
        self.assertEqual(child.wait(timeout=4), 3)
        self.assertEqual(child.stdout.read(), b'')


@unittest.skipUnless(sys.platform == 'darwin' and shutil.which('xcrun'), 'macOS compiler required')
class KeyboardBackendSelection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix='keyboard-backend-test-')
        folder = Path(cls.temporary.name)
        cls.executable = folder / 'backend-check'
        source = folder / 'backend-check.m'
        source.write_text(r'''
#define main unusedHardwareMain
#include "KeyboardBacklight.m"
#undef main

@interface BackendFake : NSObject
@property BOOL hardwareReader;
@property BOOL propertyWriter;
@property BOOL directWriter;
@property BOOL identity;
@property NSString *mode;
@property float level;
@property unsigned hardwareReads;
@property unsigned normalizedReads;
@property unsigned zeroWrites;
@end
@implementation BackendFake
- (BOOL)respondsToSelector:(SEL)selector {
    if (selector == @selector(backlightLevelForKeyboard:)) return self.hardwareReader;
    if (selector == @selector(setProperty:withKey:keyboardID:)) return self.propertyWriter;
    if (selector == @selector(setBrightness:forKeyboard:)) return self.directWriter;
    return [super respondsToSelector:selector];
}
- (NSArray *)copyKeyboardBacklightIDs {
    if ([self.mode isEqual:@"multiple"]) return @[@37, @37];
    if ([self.mode isEqual:@"empty"]) return @[];
    if ([self.mode isEqual:@"malformed"]) return (id)@"unexpected";
    return @[@38, @37];
}
- (BOOL)isKeyboardBuiltIn:(uint64_t)identifier { return self.identity && identifier == 37; }
- (float)brightnessForKeyboard:(uint64_t)identifier {
    if (identifier != 37) abort();
    self.normalizedReads++;
    if ([self.mode isEqual:@"invalid-high"]) return 1.5;
    if ([self.mode isEqual:@"invalid-nan"]) return NAN;
    if ([self.mode isEqual:@"invalid-negative"]) return -0.5;
    return self.level;
}
- (float)backlightLevelForKeyboard:(uint64_t)identifier {
    if (!self.hardwareReader || identifier != 37) abort();
    self.hardwareReads++;
    return self.level;
}
- (BOOL)apply:(float)value direct:(BOOL)direct identifier:(uint64_t)identifier {
    if (identifier != 37 || !self.identity) abort();
    printf("%s %s\n", direct ? "DIRECT" : "PROPERTY", value == 0 ? "ZERO" : "RESTORE"); fflush(stdout);
    if (value == 0) {
        self.zeroWrites++;
        if ([self.mode isEqual:@"reject"]) return NO;
        if (![self.mode isEqual:@"delayed"] || self.zeroWrites >= 3) self.level = value;
    } else self.level = value;
    return YES;
}
- (BOOL)setBrightness:(float)value forKeyboard:(uint64_t)identifier {
    if (!self.directWriter) abort();
    return [self apply:value direct:YES identifier:identifier];
}
- (BOOL)setProperty:(id)value withKey:(NSString *)key keyboardID:(uint64_t)identifier {
    if (!self.propertyWriter || ![key isEqual:@"KeyboardBacklightBrightness"]) abort();
    return [self apply:[value floatValue] direct:NO identifier:identifier];
}
@end

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        InstallKeyboardSignals();
        BackendFake *fake = [BackendFake new];
        fake.mode = argc > 1 ? @(argv[1]) : @"normal";
        fake.level = 0.375; fake.identity = YES; fake.directWriter = YES;
        fake.hardwareReader = [fake.mode hasPrefix:@"modern"];
        fake.propertyWriter = ![fake.mode isEqual:@"modern-no-writer"];
        if ([fake.mode isEqual:@"legacy-no-writer"]) fake.directWriter = NO;
        if ([fake.mode isEqual:@"identity-lost"]) fake.identity = NO;
        id reader = nil, writer = nil;
        const char *error = SelectKeyboardBackend(fake, fake,
            ![fake.mode isEqual:@"legacy-disallowed"], &reader, &writer);
        if (error) return KeyboardUnavailable(NO, error);
        if ([fake.mode hasPrefix:@"modern"]) {
            printf("READ %.3f\n", [reader backlightLevelForKeyboard:37]);
            if (!KeyboardWrite(reader, writer, 37, 0.375)) return 4;
            printf("READERS %u %u\n", fake.hardwareReads, fake.normalizedReads);
            return 0;
        }
        if ([fake.mode isEqual:@"legacy-readers"]) {
            printf("READ %.3f\n", [reader backlightLevelForKeyboard:37]);
            if (!KeyboardWrite(reader, writer, 37, 0.375)) return 4;
            printf("READERS %u %u\n", fake.hardwareReads, fake.normalizedReads);
            return 0;
        }
        if (argc == 3 && strcmp(argv[2], "identity") == 0) {
            uint64_t identifier = 0;
            error = ResolveKeyboardIdentity(fake, YES, 37, &identifier);
            if (error) return KeyboardUnavailable(NO, error);
            puts("IDENTITY OK"); return 0;
        }
        if ([fake.mode isEqual:@"recovery-external"]) {
            printf("RESTORED %u\n", KeyboardWrite(reader, writer, 38, 0.375) ? 1 : 0);
            return 0;
        }
        KeyboardTiming timing = {0.4, 25};
        return RunKeyboardBacklightSessionWithOptions(reader, writer, 37, 0.375,
            STDIN_FILENO, YES, &timing);
    }
}
''')
        build = subprocess.run([
            'xcrun', 'clang', '-fobjc-arc', '-framework', 'Foundation',
            '-I', str(ROOT / 'Sources'), str(source), '-o', str(cls.executable)
        ], capture_output=True, text=True, timeout=60)
        if build.returncode:
            cls.temporary.cleanup()
            raise AssertionError(build.stderr)

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def run_fake(self, *args):
        return subprocess.run([str(self.executable), *args], capture_output=True, timeout=3)

    def start(self, mode='normal'):
        child = subprocess.Popen([str(self.executable), mode], stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
        self.addCleanup(KeyboardBacklightSession.cleanup_child, child)
        self.assertEqual(self.line(child), b'READY 37 0.375\n')
        return child

    line = KeyboardBacklightSession.line

    def test_modern_backend_keeps_hardware_reader_and_property_writer(self):
        result = self.run_fake('modern')
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, b'READ 0.375\nPROPERTY RESTORE\nREADERS 1 0\n')

    def test_legacy_pairs_normalized_reader_with_direct_writer(self):
        result = self.run_fake('legacy-readers')
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, b'READ 0.375\nDIRECT RESTORE\nREADERS 0 1\n')

    def test_no_fallback_if_modern_writer_is_missing_or_legacy_is_disallowed(self):
        for mode, code in [('modern-no-writer', 'write_api'), ('legacy-no-writer', 'write_api'),
                           ('legacy-disallowed', 'hardware_read')]:
            result = self.run_fake(mode)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, f'UNAVAILABLE {code}\n'.encode())

    def test_identity_must_be_unique_even_for_recovery(self):
        for mode, code in [('multiple', 'identity'), ('empty', 'identity'),
                           ('malformed', 'enumeration'), ('identity-lost', 'identity')]:
            result = self.run_fake(mode, 'identity')
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, f'UNAVAILABLE {code}\n'.encode())
        result = self.run_fake('normal', 'identity')
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, b'IDENTITY OK\n')

    def test_legacy_preparation_eof_and_invalid_first_command_never_write(self):
        for command in (b'', b'x'):
            child = self.start()
            child.stdin.write(command)
            child.stdin.close()
            self.assertEqual(child.wait(timeout=2), 0)
            self.assertEqual(child.stdout.read(), b'')

    def test_legacy_restores_after_eof_signal_and_lease_expiry(self):
        for cancellation in ('eof', 'signal', 'lease'):
            child = self.start()
            child.stdin.write(b'0')
            self.assertEqual(self.line(child), b'DIRECT ZERO\n')
            if cancellation == 'eof':
                child.stdin.close()
            elif cancellation == 'signal':
                child.send_signal(signal.SIGTERM)
            self.assertEqual(child.wait(timeout=2), 0)
            self.assertEqual(child.stdout.read(), b'DIRECT RESTORE\nRESTORED 1\n')

    def test_legacy_invalid_normalized_reads_never_zero_and_restore(self):
        for mode in ('invalid-high', 'invalid-negative', 'invalid-nan'):
            child = self.start(mode)
            child.stdin.write(b'0')
            self.assertEqual(child.wait(timeout=2), 3)
            self.assertEqual(child.stdout.read(), b'DIRECT RESTORE\nRESTORED 1\n')

    def test_legacy_rejected_writes_are_bounded_and_delayed_writes_can_settle(self):
        child = self.start('reject')
        child.stdin.write(b'0')
        self.assertEqual(child.wait(timeout=2), 3)
        self.assertEqual(child.stdout.read(), b'DIRECT ZERO\n' * 10 + b'DIRECT RESTORE\nRESTORED 1\n')
        child = self.start('delayed')
        child.stdin.write(b'0')
        self.assertEqual(child.wait(timeout=2), 0)
        self.assertEqual(child.stdout.read(), b'DIRECT ZERO\n' * 3 + b'DIRECT RESTORE\nRESTORED 1\n')

    def test_legacy_identity_loss_and_external_recovery_never_write(self):
        child = self.start('identity-lost')
        child.stdin.write(b'0')
        self.assertEqual(child.wait(timeout=2), 3)
        self.assertEqual(child.stdout.read(), b'RESTORED 0\n')
        result = self.run_fake('recovery-external')
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, b'RESTORED 0\n')


if __name__ == '__main__':
    unittest.main()
