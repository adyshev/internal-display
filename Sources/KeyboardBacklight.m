#import <Foundation/Foundation.h>
#import <dlfcn.h>
#import <errno.h>
#import <poll.h>
#import <signal.h>
#import <sys/sysctl.h>
#import <time.h>
#import <unistd.h>

// Private interfaces are loaded only after command validation.
@interface NSObject (KeyboardBacklightAPI)
- (NSArray<NSNumber *> *)copyKeyboardBacklightIDs;
- (BOOL)isKeyboardBuiltIn:(uint64_t)identifier;
- (float)brightnessForKeyboard:(uint64_t)identifier;
- (float)backlightLevelForKeyboard:(uint64_t)identifier;
- (BOOL)setBrightness:(float)value forKeyboard:(uint64_t)identifier;
- (BOOL)setProperty:(id)value withKey:(NSString *)key keyboardID:(uint64_t)identifier;
@end

// Older Intel CoreBrightness exposes a normalized read/write pair but no
// hardware-level reader. Select this adapter before a session, never after a
// failed write. The session still owns every identity, lease and recovery check.
@interface LegacyKeyboardBacklightAdapter : NSObject
@property(nonatomic, strong) id keyboard;
- (instancetype)initWithKeyboard:(id)keyboard;
@end
@implementation LegacyKeyboardBacklightAdapter
- (instancetype)initWithKeyboard:(id)keyboard {
    if ((self = [super init])) _keyboard = keyboard;
    return self;
}
- (BOOL)isKeyboardBuiltIn:(uint64_t)identifier {
    return [self.keyboard isKeyboardBuiltIn:identifier];
}
- (float)backlightLevelForKeyboard:(uint64_t)identifier {
    float value = [self.keyboard brightnessForKeyboard:identifier];
    return isfinite(value) && value >= 0 && value <= 1 ? value : NAN;
}
- (BOOL)setProperty:(id)value withKey:(NSString *)key keyboardID:(uint64_t)identifier {
    if (![key isEqualToString:@"KeyboardBacklightBrightness"] ||
        ![value isKindOfClass:[NSNumber class]]) return NO;
    float brightness = [value floatValue];
    if (!isfinite(brightness) || brightness < 0 || brightness > 1) return NO;
    return [self.keyboard setBrightness:brightness forKeyboard:identifier];
}
@end

static BOOL KeyboardAllowsLegacyReadback(void) {
#if defined(__x86_64__)
    int translated = 0; size_t size = sizeof(translated);
    if (sysctlbyname("sysctl.proc_translated", &translated, &size, NULL, 0) == 0 && translated) return NO;
    int arm = 0; size = sizeof(arm);
    if (sysctlbyname("hw.optional.arm64", &arm, &size, NULL, 0) == 0 && arm) return NO;
    return YES;
#else
    return NO;
#endif
}

static const char *SelectKeyboardBackend(id keyboard, id system, BOOL legacyAllowed,
                                         id *readback, id *writer) {
    *readback = nil; *writer = nil;
    if (!keyboard) return "client";
    if (![keyboard respondsToSelector:@selector(copyKeyboardBacklightIDs)]) return "enumeration_api";
    if (![keyboard respondsToSelector:@selector(isKeyboardBuiltIn:)]) return "identity_api";
    if (![keyboard respondsToSelector:@selector(brightnessForKeyboard:)]) return "brightness_api";
    if ([keyboard respondsToSelector:@selector(backlightLevelForKeyboard:)]) {
        if (![system respondsToSelector:@selector(setProperty:withKey:keyboardID:)]) return "write_api";
        *readback = keyboard; *writer = system;
        return NULL;
    }
    if (!legacyAllowed) return "hardware_read";
    if (![keyboard respondsToSelector:@selector(setBrightness:forKeyboard:)]) return "write_api";
    id adapter = [[LegacyKeyboardBacklightAdapter alloc] initWithKeyboard:keyboard];
    *readback = adapter; *writer = adapter;
    return NULL;
}

static const char *ResolveKeyboardIdentity(id keyboard, BOOL recovery, uint64_t recoveryID,
                                           uint64_t *selected) {
    NSArray *identifiers = [keyboard copyKeyboardBacklightIDs];
    if (![identifiers isKindOfClass:[NSArray class]] || identifiers.count > 64) return "enumeration";
    uint64_t builtIn = 0;
    unsigned matches = 0;
    for (NSNumber *identifier in identifiers) {
        if (![identifier isKindOfClass:[NSNumber class]]) return "enumeration";
        if ([keyboard isKeyboardBuiltIn:identifier.unsignedLongLongValue]) {
            builtIn = identifier.unsignedLongLongValue; ++matches;
        }
    }
    if (matches != 1 || (recovery && builtIn != recoveryID)) return "identity";
    *selected = builtIn;
    return NULL;
}

static volatile sig_atomic_t keyboardInterrupted = 0;
static void KeyboardSignal(int signal) { keyboardInterrupted = signal; }
static void InstallKeyboardSignals(void) {
    struct sigaction action = {0};
    action.sa_handler = KeyboardSignal;
    sigemptyset(&action.sa_mask);
    sigaction(SIGINT, &action, NULL);
    sigaction(SIGTERM, &action, NULL);
    signal(SIGPIPE, SIG_IGN);
}
static double KeyboardNow(void) {
    struct timespec time;
    clock_gettime(CLOCK_MONOTONIC, &time);
    return time.tv_sec + time.tv_nsec / 1e9;
}
typedef struct { double leaseSeconds; int checkMilliseconds; } KeyboardTiming;
static const KeyboardTiming keyboardProductionTiming = {10, 200};
static BOOL KeyboardWrite(id keyboard, id system, uint64_t identifier, float value) {
    // Recheck ownership before every write, including restoration.
    if (![keyboard isKeyboardBuiltIn:identifier]) return NO;
    return [system setProperty:@(value) withKey:@"KeyboardBacklightBrightness" keyboardID:identifier];
}

// Unlike ON restoration, a zero request must still have a live lease AFTER
// private identity lookup returns. A delayed lookup must never darken the keys
// after the parent's recovery or after EOF/signal cancellation.
static int KeyboardZero(id keyboard, id system, uint64_t identifier, int inputFD, double deadline) {
    if (![keyboard isKeyboardBuiltIn:identifier]) return 0;
    struct pollfd input = { .fd = inputFD, .events = POLLIN | POLLHUP };
    int ready = poll(&input, 1, 0);
    if (ready < 0 || (input.revents & (POLLHUP | POLLERR | POLLNVAL)) ||
        keyboardInterrupted || KeyboardNow() >= deadline) return -1;
    return [system setProperty:@0 withKey:@"KeyboardBacklightBrightness" keyboardID:identifier] ? 1 : 0;
}

// Same session loop is tested using fake Objective-C clients and real pipes.
static int RunKeyboardBacklightSessionWithOptions(id keyboard, id system, uint64_t identifier,
                                                  float original, int inputFD, BOOL managed,
                                                  const KeyboardTiming *timing) {
    if (managed) printf("READY %llu %.9g\n", (unsigned long long)identifier, original);
    else puts("READY");
    if (fflush(stdout) == EOF) return 3;
    char command = 0;
    ssize_t count;
    do { count = read(inputFD, &command, 1); }
    while (count < 0 && errno == EINTR && !keyboardInterrupted);
    if (keyboardInterrupted || count == 0 || (count == 1 && command != '0')) return 0;
    if (count < 0) return 3;

    BOOL failed = NO, acceptedOverride = NO;
    unsigned unconfirmed = 0;
    double leaseDeadline = KeyboardNow() + timing->leaseSeconds;
    double nextCheck = KeyboardNow();
    while (!keyboardInterrupted) {
        @autoreleasepool {
            double now = KeyboardNow();
            if (now >= leaseDeadline) break;
            double deadline = MIN(leaseDeadline, nextCheck);
            int timeout = (int)MAX(0, (deadline - now) * 1000);
            if (timeout > timing->checkMilliseconds) timeout = timing->checkMilliseconds;
            struct pollfd input = { .fd = inputFD, .events = POLLIN | POLLHUP };
            int ready = poll(&input, 1, timeout);
            if (ready < 0 && errno == EINTR) continue;
            if (ready < 0 || (input.revents & (POLLERR | POLLNVAL))) { failed = YES; break; }
            // EOF/signal/expiry wins over a correction and queued renewals.
            if ((input.revents & POLLHUP) || keyboardInterrupted || KeyboardNow() >= leaseDeadline) break;
            if (input.revents & POLLIN) {
                char bytes[64];
                count = read(inputFD, bytes, sizeof(bytes));
                if (count < 0 && errno == EINTR) continue;
                if (count == 0) break;
                if (count < 0) { failed = YES; break; }
                BOOL renew = YES;
                for (ssize_t index = 0; index < count; ++index) {
                    if (bytes[index] != 'K') { renew = NO; break; }
                }
                if (!renew) break; // A repeated 0 or any malformed byte cancels.
                if (keyboardInterrupted || KeyboardNow() >= leaseDeadline) break;
                leaseDeadline = KeyboardNow() + timing->leaseSeconds;
            }
            if (KeyboardNow() < nextCheck) continue;
            nextCheck = KeyboardNow() + timing->checkMilliseconds / 1000.0;
            float level = [keyboard backlightLevelForKeyboard:identifier];
            if (acceptedOverride && isfinite(level) && level == 0) {
                unconfirmed = 0;
                continue;
            }
            // Bound failed/asynchronous overrides to ten checks (normally 2s).
            if (++unconfirmed > 10) { failed = YES; break; }
            if (!isfinite(level) || level < 0) continue;
            if (keyboardInterrupted || KeyboardNow() >= leaseDeadline) break;
            int accepted = KeyboardZero(keyboard, system, identifier, inputFD, leaseDeadline);
            if (accepted < 0) break;
            acceptedOverride = acceptedOverride || accepted > 0;
        }
    }
    // The original belongs to this pre-OFF session, never a later correction.
    BOOL restored = KeyboardWrite(keyboard, system, identifier, original);
    usleep(150000);
    if (managed) { printf("RESTORED %u\n", restored ? 1 : 0); fflush(stdout); }
    if (failed || !restored) {
        fprintf(stderr, "Keyboard backlight control could not be verified on this Mac.\n");
        return 3;
    }
    return 0;
}
static int RunKeyboardBacklightSession(id keyboard, id system, uint64_t identifier,
                                       float original, int inputFD) {
    return RunKeyboardBacklightSessionWithOptions(keyboard, system, identifier, original,
                                                  inputFD, NO, &keyboardProductionTiming);
}
static BOOL ParseKeyboardID(const char *text, uint64_t *identifier) {
    if (!text || !*text) return NO;
    for (const char *next = text; *next; ++next) if (*next < '0' || *next > '9') return NO;
    errno = 0;
    char *end = NULL;
    unsigned long long value = strtoull(text, &end, 10);
    if (errno == ERANGE || !end || *end) return NO;
    *identifier = (uint64_t)value;
    return YES;
}
static BOOL ParseKeyboardBrightness(const char *text, float *brightness) {
    if (!text || !*text || *text < '0' || *text > '9') return NO;
    errno = 0;
    char *end = NULL;
    float value = strtof(text, &end);
    if (errno == ERANGE || end == text || !end || *end || !isfinite(value) || value < 0 || value > 1) return NO;
    *brightness = value;
    return YES;
}
static int KeyboardUnavailable(BOOL recovery, const char *code) {
    if (recovery) { puts("RESTORED 0"); fflush(stdout); }
    else { printf("UNAVAILABLE %s\n", code); fflush(stdout); }
    return 2;
}
int main(int argc, const char *argv[]) {
    InstallKeyboardSignals();
    BOOL check = argc == 2 && strcmp(argv[1], "--check") == 0;
    BOOL managed = argc == 2 && strcmp(argv[1], "--managed") == 0;
    BOOL recovery = argc >= 2 && strcmp(argv[1], "--restore") == 0;
    uint64_t recoveryID = 0;
    float recoveryBrightness = 0;
    if (recovery) {
        if (argc != 4 || !ParseKeyboardID(argv[2], &recoveryID) ||
            !ParseKeyboardBrightness(argv[3], &recoveryBrightness)) return KeyboardUnavailable(YES, "arguments");
    } else if (argc != 1 && !check && !managed) return 2;
    @autoreleasepool {
        if (!dlopen("/System/Library/PrivateFrameworks/CoreBrightness.framework/CoreBrightness", RTLD_NOW)) return KeyboardUnavailable(recovery, "framework");
        id keyboard = [NSClassFromString(@"KeyboardBrightnessClient") new];
        id system = [NSClassFromString(@"BrightnessSystemClient") new];
        id readback = nil, writer = nil;
        const char *unavailable = SelectKeyboardBackend(keyboard, system, KeyboardAllowsLegacyReadback(), &readback, &writer);
        if (unavailable) return KeyboardUnavailable(recovery, unavailable);
        uint64_t identifier = 0;
        unavailable = ResolveKeyboardIdentity(keyboard, recovery, recoveryID, &identifier);
        if (unavailable) return KeyboardUnavailable(recovery, unavailable);
        if (recovery) {
            BOOL restored = KeyboardWrite(readback, writer, identifier, recoveryBrightness);
            usleep(150000);
            printf("RESTORED %u\n", restored ? 1 : 0); fflush(stdout);
            return restored ? 0 : 3;
        }
        float original = [keyboard brightnessForKeyboard:identifier];
        if (!isfinite(original) || original < 0 || original > 1) return KeyboardUnavailable(NO, "brightness");
        if (check) {
            puts("Built-in keyboard ready (read-only)");
            return 0;
        }
        return managed ? RunKeyboardBacklightSessionWithOptions(readback, writer, identifier, original,
                             STDIN_FILENO, YES, &keyboardProductionTiming)
                       : RunKeyboardBacklightSession(readback, writer, identifier, original, STDIN_FILENO);
    }
}
