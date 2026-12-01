/* Session-owned built-in panel power on eligible Apple Silicon portables.
 * Default/--check never resolves or calls a setter.
 * Private API acknowledgements are not physical power-state measurements. */
#include <CoreFoundation/CoreFoundation.h>
#include <CoreGraphics/CoreGraphics.h>
#include <IOKit/IOKitLib.h>
#include <dlfcn.h>
#include <errno.h>
#include <limits.h>
#include <mach/mach.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/sysctl.h>
#include <time.h>
#include <unistd.h>
#include "PanelCompatibility.h"

typedef void *FBRef;
typedef kern_return_t (*OpenFn)(io_service_t, task_port_t, unsigned int, FBRef *);
typedef kern_return_t (*GetIDFn)(FBRef, uint32_t *);
typedef kern_return_t (*GetSizeFn)(FBRef, CGSize *);
typedef kern_return_t (*PowerFn)(FBRef, uint32_t);
typedef struct { void *library; OpenFn open; GetIDFn getID; GetSizeFn getSize; PowerFn power; } API;
typedef struct { io_service_t service; uint64_t registryID; FBRef framebuffer; uint32_t framebufferID; } Panel;
typedef struct { API api; Panel panel; } Hardware;
static volatile sig_atomic_t interrupted = 0;

static void signalHandler(int sig) { interrupted = sig; }
static void installSignals(void) {
    struct sigaction action = {0};
    action.sa_handler = signalHandler;
    sigemptyset(&action.sa_mask);
    sigaction(SIGINT, &action, NULL);
    sigaction(SIGTERM, &action, NULL);
    signal(SIGPIPE, SIG_IGN);
}
static double nowSeconds(void) {
    struct timespec time;
    clock_gettime(CLOCK_MONOTONIC, &time);
    return time.tv_sec + time.tv_nsec / 1e9;
}
static CFTypeRef property(io_registry_entry_t service, CFStringRef key) {
    return IORegistryEntryCreateCFProperty(service, key, NULL, 0);
}
static bool panelDimensions(io_service_t service, int64_t *width, int64_t *height) {
    CFTypeRef w = property(service, CFSTR("DisplayWidth"));
    CFTypeRef h = property(service, CFSTR("DisplayHeight"));
    bool good = w && h && CFGetTypeID(w) == CFNumberGetTypeID() &&
        CFGetTypeID(h) == CFNumberGetTypeID() && !CFNumberIsFloatType(w) && !CFNumberIsFloatType(h) &&
        CFNumberGetValue(w, kCFNumberSInt64Type, width) &&
        CFNumberGetValue(h, kCFNumberSInt64Type, height) && validDimensions(*width, *height);
    if (w) CFRelease(w);
    if (h) CFRelease(h);
    return good;
}
static bool systemMatches(void) {
    char version[64] = {0};
    int arm64 = 0;
    size_t versionSize = sizeof(version), architectureSize = sizeof(arm64);
    if (sysctlbyname("hw.optional.arm64", &arm64, &architectureSize, NULL, 0) || arm64 != 1 ||
        sysctlbyname("kern.osproductversion", version, &versionSize, NULL, 0) ||
        !memchr(version, 0, sizeof(version)) || !supportedOS(version)) return false;
    // Distinguish portable hardware without a marketing-name/model allowlist.
    io_service_t battery = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("AppleSmartBattery"));
    if (!battery) return false;
    IOObjectRelease(battery);
    return true;
}
static bool loadAPI(API *api, bool mutation) {
    memset(api, 0, sizeof(*api));
    api->library = dlopen("/System/Library/PrivateFrameworks/IOMobileFramebuffer.framework/IOMobileFramebuffer", RTLD_NOW | RTLD_LOCAL);
    if (!api->library) return false;
    api->open = (OpenFn)dlsym(api->library, "IOMobileFramebufferOpen");
    api->getID = (GetIDFn)dlsym(api->library, "IOMobileFramebufferGetID");
    api->getSize = (GetSizeFn)dlsym(api->library, "IOMobileFramebufferGetDisplaySize");
    if (mutation) api->power = (PowerFn)dlsym(api->library, "IOMobileFramebufferRequestPowerChange");
    return api->open && api->getID && api->getSize && (!mutation || api->power);
}
static bool identityMatches(io_service_t service, uint64_t requiredID) {
    io_name_t className = {0};
    uint64_t registryID = 0;
    if (IOObjectGetClass(service, className) || strcmp(className, "IOMobileFramebufferShim") != 0) return false;
    if (IORegistryEntryGetRegistryEntryID(service, &registryID) || !registryID ||
        (requiredID && registryID != requiredID)) return false;
    CFTypeRef match = property(service, CFSTR("IONameMatched"));
    CFTypeRef external = property(service, CFSTR("external"));
    char matchedName[128] = {0};
    int64_t width = 0, height = 0;
    bool good = match && CFGetTypeID(match) == CFStringGetTypeID() &&
        CFStringGetCString(match, matchedName, sizeof(matchedName), kCFStringEncodingUTF8) &&
        !external && panelDimensions(service, &width, &height);
    if (match) CFRelease(match);
    if (external) CFRelease(external);
    io_registry_entry_t parent = IO_OBJECT_NULL;
    if (IORegistryEntryGetParentEntry(service, kIOServicePlane, &parent) != KERN_SUCCESS) return false;
    io_name_t name = {0}, parentClass = {0};
    bool parentRead = IORegistryEntryGetName(parent, name) == KERN_SUCCESS &&
        IOObjectGetClass(parent, parentClass) == KERN_SUCCESS;
    external = property(parent, CFSTR("external"));
    good = good && parentRead && internalRoute(matchedName, name, parentClass, false, external != NULL);
    if (external) CFRelease(external);
    IOObjectRelease(parent);
    return good;
}
static bool findPanel(API *api, Panel *panel, uint64_t requiredID) {
    memset(panel, 0, sizeof(*panel));
    if (!systemMatches()) return false;
    io_iterator_t iterator = IO_OBJECT_NULL;
    if (IOServiceGetMatchingServices(kIOMainPortDefault, IOServiceMatching("IOMobileFramebuffer"), &iterator) != KERN_SUCCESS) return false;
    unsigned matches = 0;
    io_service_t service;
    while ((service = IOIteratorNext(iterator))) {
        if (identityMatches(service, 0)) {
            ++matches;
            if (!panel->service) panel->service = service;
            else IOObjectRelease(service);
        } else IOObjectRelease(service);
    }
    IOObjectRelease(iterator);
    if (!panel->service || IORegistryEntryGetRegistryEntryID(panel->service, &panel->registryID) ||
        !uniquePanel(matches, panel->registryID, requiredID)) return false;
    if (api->open(panel->service, mach_task_self(), 0, &panel->framebuffer) != KERN_SUCCESS || !panel->framebuffer) return false;
    uint32_t identifier = UINT32_MAX;
    CGSize size = {0};
    int64_t width = 0, height = 0;
    // This getter returns an opaque ID, not a channel number. Selection is
    // established above by the unique internal registry route. Bind the getter
    // identity to this retained session and revalidate it before every request.
    if (!panelDimensions(panel->service, &width, &height) ||
        api->getID(panel->framebuffer, &identifier) != KERN_SUCCESS || identifier == UINT32_MAX ||
        api->getSize(panel->framebuffer, &size) != KERN_SUCCESS || size.width != width || size.height != height) return false;
    panel->framebufferID = identifier;
    return true;
}
typedef struct { unsigned builtIn, external; } DesktopState;
static bool readDesktopState(DesktopState *state) {
    CGDirectDisplayID displays[32];
    uint32_t count = 0;
    memset(state, 0, sizeof(*state));
    if (CGGetOnlineDisplayList(32, displays, &count) != kCGErrorSuccess || count >= 32) return false;
    unsigned onlineBuiltIn = 0;
    for (uint32_t index = 0; index < count; ++index) {
        CGDirectDisplayID display = displays[index];
        if (CGDisplayIsBuiltin(display)) ++onlineBuiltIn;
        if (!CGDisplayIsOnline(display) || !CGDisplayIsActive(display) ||
            CGDisplayIsAsleep(display) || CGDisplayIsInMirrorSet(display)) continue;
        if (CGDisplayIsBuiltin(display)) ++state->builtIn;
        else ++state->external;
    }
    return onlineBuiltIn == 1;
}
static bool desktopEligible(bool allowNoExternal) {
    DesktopState state;
    return readDesktopState(&state) && state.builtIn == 1 && (allowNoExternal || state.external > 0);
}

#include "PanelSessionProtocol.h"

static bool hardwareDesktopReady(void *context, bool allowNoExternal) {
    (void)context;
    return desktopEligible(allowNoExternal);
}
static int hardwareExternalStatus(void *context) {
    (void)context;
    DesktopState state;
    if (!readDesktopState(&state)) return -1;
    return state.external > 0 ? 1 : 0;
}
static bool hardwareIdentity(void *context) {
    Hardware *hardware = context;
    Panel *panel = &hardware->panel;
    uint32_t identifier = UINT32_MAX;
    CGSize size = {0};
    int64_t width = 0, height = 0;
    // Recovery checks the retained service, never the active desktop/main monitor.
    return identityMatches(panel->service, panel->registryID) &&
        panelDimensions(panel->service, &width, &height) &&
        hardware->api.getID(panel->framebuffer, &identifier) == KERN_SUCCESS &&
        identifier != UINT32_MAX && identifier == panel->framebufferID &&
        hardware->api.getSize(panel->framebuffer, &size) == KERN_SUCCESS && size.width == width && size.height == height;
}
static bool hardwarePower(void *context, uint32_t requested) {
    Hardware *hardware = context;
    if (!hardware->api.power) return false;
    kern_return_t result = hardware->api.power(hardware->panel.framebuffer, requested);
    fprintf(stderr, "Built-in panel power request=%u result=0x%x (API acknowledgement only)\n", requested, result);
    return result == KERN_SUCCESS;
}
static const PanelOperations hardwareOperations = {
    hardwareDesktopReady, hardwareExternalStatus, hardwareIdentity, hardwarePower
};
static bool parseRegistryID(const char *text, uint64_t *identifier) {
    if (!text || !*text) return false;
    for (const char *character = text; *character; ++character) {
        if (*character < '0' || *character > '9') return false;
    }
    errno = 0;
    char *end = NULL;
    unsigned long long value = strtoull(text, &end, 10);
    if (errno == ERANGE || !end || *end || !value) return false;
    *identifier = (uint64_t)value;
    return true;
}
typedef enum { ModeInvalid, ModeCheck, ModeSession, ModeRestore } CommandMode;
typedef struct { CommandMode mode; uint64_t registryID; bool allowNoExternal; } CommandOptions;
static bool parseOptions(int argc, char **argv, CommandOptions *options) {
    memset(options, 0, sizeof(*options));
    if (argc == 1 || (argc >= 2 && strcmp(argv[1], "--check") == 0)) {
        if (argc > 3 || (argc == 3 && strcmp(argv[2], "--allow-no-external") != 0)) return false;
        options->mode = ModeCheck;
        options->allowNoExternal = argc == 3;
        return true;
    }
    if (argc < 3 || argc > 4 || !parseRegistryID(argv[2], &options->registryID)) return false;
    if (strcmp(argv[1], "--session") == 0) {
        if (argc == 4 && strcmp(argv[3], "--allow-no-external") != 0) return false;
        options->mode = ModeSession;
        options->allowNoExternal = argc == 4;
        return true;
    }
    if (argc == 3 && strcmp(argv[1], "--restore") == 0) {
        options->mode = ModeRestore;
        return true;
    }
    return false;
}
int main(int argc, char **argv) {
    installSignals();
    Hardware hardware = {0};
    CommandOptions options;
    if (!parseOptions(argc, argv, &options)) {
        fputs("Usage: PanelPower [--check [--allow-no-external] | --session <registryID> [--allow-no-external] | --restore <registryID>]\n", stderr);
        return 2;
    }
    if (options.mode == ModeCheck) {
        if (!loadAPI(&hardware.api, false) || !findPanel(&hardware.api, &hardware.panel, 0) || !desktopEligible(options.allowNoExternal)) return 2;
        return dprintf(STDOUT_FILENO, "PANEL %llu\n", (unsigned long long)hardware.panel.registryID) >= 0 ? 0 : 2;
    }
    if (!loadAPI(&hardware.api, true) || !findPanel(&hardware.api, &hardware.panel, options.registryID)) {
        if (options.mode == ModeRestore) (void)dprintf(STDOUT_FILENO, "RESTORED 0\n");
        return 2;
    }
    if (options.mode == ModeRestore) {
        bool restored = restorePanel(&hardware, &hardwareOperations, productionTiming.restoreRetryMicroseconds);
        bool reported = dprintf(STDOUT_FILENO, "RESTORED %u\n", restored ? 1 : 0) >= 0;
        return restored && reported ? 0 : 3;
    }
    return runPanelSession(&hardware, &hardwareOperations, &productionTiming,
                           STDIN_FILENO, STDOUT_FILENO, options.allowNoExternal);
}
