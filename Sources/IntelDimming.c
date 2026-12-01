/* Experimental Intel-only brightness backend. Never requests panel power,
 * changes desktop topology, gamma, or automatic-brightness preferences. */
#include <CoreGraphics/CoreGraphics.h>
#include <ColorSync/ColorSync.h>
#include <IOKit/graphics/IOGraphicsLib.h>
#include <IOKit/IOKitLib.h>
#include <sys/sysctl.h>
#include <dlfcn.h>
#include <poll.h>
#include <signal.h>
#include <unistd.h>
#include <time.h>
#include <math.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdbool.h>
#include <stdint.h>
static volatile sig_atomic_t interrupted;
static void signalHandler(int sig) { interrupted = sig; }
static double nowSeconds(void) {
    struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + t.tv_nsec / 1e9;
}
#include "PanelSessionProtocol.h"

typedef struct {
    CGDirectDisplayID display;
    CFUUIDRef uuid;
    float original;
    bool dimmed;
} IntelPanel;
static bool nativeIntel(void) {
#if !defined(__x86_64__)
    return false;
#else
    #ifndef ID_ROSETTA_TESTING
    int translated = 0; size_t translatedSize = sizeof(translated);
    if (sysctlbyname("sysctl.proc_translated", &translated, &translatedSize, NULL, 0) == 0 && translated) return false;
    int arm = 0; size_t size = sizeof(arm);
    if (sysctlbyname("hw.optional.arm64", &arm, &size, NULL, 0) == 0 && arm) return false;
    #endif
    io_service_t battery = IOServiceGetMatchingService(kIOMasterPortDefault, IOServiceMatching("AppleSmartBattery"));
    if (!battery) return false;
    IOObjectRelease(battery); return true;
#endif
}
typedef int (*GetBrightness)(CGDirectDisplayID, float *);
typedef int (*SetBrightness)(CGDirectDisplayID, float);
typedef bool (*CanBrightness)(CGDirectDisplayID);
static GetBrightness getBrightness;
static SetBrightness setBrightness;
static CanBrightness canBrightness;
static bool loadBrightnessAPI(bool mutation) {
    void *library = dlopen("/System/Library/PrivateFrameworks/DisplayServices.framework/DisplayServices", RTLD_NOW | RTLD_LOCAL);
    if (!library) return false;
    getBrightness = (GetBrightness)dlsym(library, "DisplayServicesGetBrightness");
    canBrightness = (CanBrightness)dlsym(library, "DisplayServicesCanChangeBrightness");
    if (mutation) setBrightness = (SetBrightness)dlsym(library, "DisplayServicesSetBrightness");
    return getBrightness && canBrightness && (!mutation || setBrightness);
}
static bool brightness(IntelPanel *p, float *value) {
    return getBrightness && getBrightness(p->display, value) == 0 &&
        isfinite(*value) && *value >= 0 && *value <= 1;
}
/* A display ID alone is never sufficient authorization for a write. */
static bool intelIdentity(void *context) {
    IntelPanel *p = context;
    if (!CGDisplayIsBuiltin(p->display) || !canBrightness || !canBrightness(p->display) || !p->uuid) return false;
    CFUUIDRef current = CGDisplayCreateUUIDFromDisplayID(p->display);
    bool matches = current && CFEqual(current, p->uuid);
    if (current) CFRelease(current);
    return matches;
}
static int externalState(IntelPanel *p) {
    CGDirectDisplayID ids[32]; uint32_t count = 0; unsigned internal = 0, external = 0;
    if (CGGetOnlineDisplayList(32, ids, &count) || count >= 32) return -1;
    for (uint32_t i = 0; i < count; i++) {
        if (CGDisplayIsBuiltin(ids[i])) {
            if (ids[i] != p->display || CGDisplayIsInMirrorSet(ids[i])) return -1;
            internal++;
        } else if (CGDisplayIsActive(ids[i]) && !CGDisplayIsAsleep(ids[i]) && !CGDisplayIsInMirrorSet(ids[i])) external++;
    }
    return internal == 1 ? (external > 0 ? 1 : 0) : -1;
}
static bool intelReady(void *context, bool allowNoExternal) {
    IntelPanel *p = context; int external = externalState(p); float current;
    return intelIdentity(p) && external >= 0 && (allowNoExternal || external > 0) &&
        CGDisplayIsActive(p->display) && !CGDisplayIsAsleep(p->display) &&
        brightness(p, &current) && current == p->original;
}
static int intelExternal(void *context) {
    IntelPanel *p = context; float current;
    // Do not fight the user's brightness keys or automatic brightness. Restore.
    if (!intelIdentity(p) || (p->dimmed && (!brightness(p, &current) || current > 0.001f))) return -1;
    return externalState(p);
}
static bool intelWrite(void *context, uint32_t requested) {
    IntelPanel *p = context;
    if (requested > 1 || !intelIdentity(p)) return false;
    float target = requested ? p->original : 0;
    if (!setBrightness) return false;
    int result = setBrightness(p->display, target);
    float observed = -1;
    bool ok = result == kIOReturnSuccess && brightness(p, &observed) && fabsf(observed - target) < 0.001f;
    p->dimmed = requested == 0;
    return ok;
}
static const PanelOperations intelOperations = {intelReady, intelExternal, intelIdentity, intelWrite};
static uint64_t makeToken(uint32_t display, float original) {
    uint32_t bits; memcpy(&bits, &original, sizeof(bits));
    return ((uint64_t)display << 32) | bits;
}
static bool decodeToken(uint64_t token, uint32_t *display, float *original) {
    uint32_t bits = (uint32_t)token;
    *display = (uint32_t)(token >> 32); memcpy(original, &bits, sizeof(bits));
    return *display && isfinite(*original) && *original > 0 && *original <= 1;
}
static bool discover(IntelPanel *p, uint64_t token) {
    if (!nativeIntel()) return false;
    CGDirectDisplayID ids[32]; uint32_t count = 0; unsigned matches = 0;
    if (CGGetOnlineDisplayList(32, ids, &count) || count >= 32) return false;
    for (uint32_t i = 0; i < count; i++) if (CGDisplayIsBuiltin(ids[i])) { p->display = ids[i]; matches++; }
    if (matches != 1) return false;
    p->uuid = CGDisplayCreateUUIDFromDisplayID(p->display);
    if (!p->uuid) return false;
    if (token) {
        uint32_t expected;
        if (!decodeToken(token, &expected, &p->original) || expected != p->display) return false;
    } else if (!brightness(p, &p->original) || p->original <= 0) return false;
    return intelIdentity(p);
}
int main(int argc, char **argv) {
    struct sigaction action = {0}; action.sa_handler = signalHandler; sigemptyset(&action.sa_mask);
    sigaction(SIGINT, &action, NULL); sigaction(SIGTERM, &action, NULL); signal(SIGPIPE, SIG_IGN);
    bool check = argc == 1 || (argc >= 2 && !strcmp(argv[1], "--check"));
    bool session = argc >= 2 && !strcmp(argv[1], "--session");
    bool restore = argc >= 2 && !strcmp(argv[1], "--restore");
    bool allow = false; uint64_t token = 0;
    if (check) {
        if (argc > 3 || (argc == 3 && strcmp(argv[2], "--allow-no-external"))) return 2;
        allow = argc == 3;
    } else {
        if ((!session && !restore) || argc < 3 || argc > (restore ? 3 : 4)) return 2;
        for (const char *c = argv[2]; *c; c++) if (*c < '0' || *c > '9') return 2;
        errno = 0; char *end; token = strtoull(argv[2], &end, 10);
        if (!token || errno || *end) return 2;
        if (argc == 4) { if (strcmp(argv[3], "--allow-no-external")) return 2; allow = true; }
    }
    IntelPanel panel = {0};
    if (!loadBrightnessAPI(!check) || !discover(&panel, token)) return 2;
    if (check) {
        if (!intelReady(&panel, allow)) return 2;
        return dprintf(1, "PANEL %llu\n", (unsigned long long)makeToken(panel.display, panel.original)) > 0 ? 0 : 2;
    }
    if (restore) {
        bool ok = restorePanel(&panel, &intelOperations, productionTiming.restoreRetryMicroseconds);
        dprintf(1, "RESTORED %u\n", ok ? 1 : 0); return ok ? 0 : 3;
    }
    return runPanelSession(&panel, &intelOperations, &productionTiming, 0, 1, allow);
}
