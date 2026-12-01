/* Synthetic services only: no live matching, opening or power requests. */
#include <CoreFoundation/CoreFoundation.h>
#include <CoreGraphics/CoreGraphics.h>
#include <IOKit/IOKitLib.h>
#include <sys/sysctl.h>
#include <assert.h>
#include <dlfcn.h>
#include <string.h>
static int fakeSysctl(const char *, void *, size_t *, void *, size_t);
static io_service_t fakeBattery(mach_port_t, CFDictionaryRef);
static kern_return_t fakeServices(mach_port_t, CFDictionaryRef, io_iterator_t *);
static io_object_t fakeNext(io_iterator_t);
static kern_return_t fakeRelease(io_object_t);
static kern_return_t fakeClass(io_object_t, io_name_t);
static kern_return_t fakeID(io_registry_entry_t, uint64_t *);
static CFTypeRef fakeProperty(io_registry_entry_t, CFStringRef, CFAllocatorRef, IOOptionBits);
static kern_return_t fakeParent(io_registry_entry_t, const io_name_t, io_registry_entry_t *);
static kern_return_t fakeName(io_registry_entry_t, io_name_t);
#define sysctlbyname fakeSysctl
#define IOServiceGetMatchingService fakeBattery
#define IOServiceGetMatchingServices fakeServices
#define IOIteratorNext fakeNext
#define IOObjectRelease fakeRelease
#define IOObjectGetClass fakeClass
#define IORegistryEntryGetRegistryEntryID fakeID
#define IORegistryEntryCreateCFProperty fakeProperty
#define IORegistryEntryGetParentEntry fakeParent
#define IORegistryEntryGetName fakeName
static CGError fakeDisplays(uint32_t, CGDirectDisplayID *, uint32_t *);
static uint32_t fakeBuiltin(CGDirectDisplayID);
static uint32_t fakeOnline(CGDirectDisplayID);
static uint32_t fakeActive(CGDirectDisplayID);
static uint32_t fakeAsleep(CGDirectDisplayID);
static uint32_t fakeMirrored(CGDirectDisplayID);
#define CGGetOnlineDisplayList fakeDisplays
#define CGDisplayIsBuiltin fakeBuiltin
#define CGDisplayIsOnline fakeOnline
#define CGDisplayIsActive fakeActive
#define CGDisplayIsAsleep fakeAsleep
#define CGDisplayIsInMirrorSet fakeMirrored
static unsigned setterLookups;
static bool missingAPI;
static void *fakeDlopen(const char *path, int flags) { (void)path; (void)flags; return (void *)1; }
static void *fakeDlsym(void *library, const char *name) {
    (void)library;
    if (!strcmp(name, "IOMobileFramebufferRequestPowerChange")) ++setterLookups;
    return missingAPI ? NULL : (void *)1;
}
#define dlopen fakeDlopen
#define dlsym fakeDlsym
#define main unusedHardwareMain
#include "PanelPower.c"
#undef main
static unsigned displayCount = 2;
static bool duplicateBuiltin, sleeping, mirrored, inactive, displayError, apiError;
static CGError fakeDisplays(uint32_t capacity, CGDirectDisplayID *out, uint32_t *count) {
    *count=displayCount;
    for(unsigned i=0;i<displayCount && i<capacity;i++) out[i]=i+1;
    return displayError ? kCGErrorFailure : kCGErrorSuccess;
}
static uint32_t fakeBuiltin(CGDirectDisplayID d) { return d==1 || duplicateBuiltin; }
static uint32_t fakeOnline(CGDirectDisplayID d) { (void)d; return 1; }
static uint32_t fakeActive(CGDirectDisplayID d) { return d!=1 || !inactive; }
static uint32_t fakeAsleep(CGDirectDisplayID d) { return d==1 && sleeping; }
static uint32_t fakeMirrored(CGDirectDisplayID d) { (void)d; return mirrored; }
static const char *os = "26.0";
static int arm = 1;
static bool battery = true, duplicate, externalMarker, parentExternal, wrongClass, wrongParent, missingSize;
static int64_t width = 3024, height = 1964;
static const char *route = "disp0,t600x";
static uint32_t framebufferID;
static bool unwrittenID;
static int cursor, opened;
static double apiWidth = 3024, apiHeight = 1964;
static int fakeSysctl(const char *name, void *out, size_t *size, void *unused, size_t unusedSize) {
    (void)size; (void)unused; (void)unusedSize;
    if (!strcmp(name, "hw.optional.arm64")) memcpy(out, &arm, sizeof(arm));
    else if (!strcmp(name, "kern.osproductversion")) strcpy(out, os);
    else return -1;
    return 0;
}
static io_service_t fakeBattery(mach_port_t port, CFDictionaryRef match) {
    (void)port; CFRelease(match); return battery ? 9 : 0;
}
static kern_return_t fakeServices(mach_port_t port, CFDictionaryRef match, io_iterator_t *out) {
    (void)port; CFRelease(match); cursor=0; *out=99; return 0;
}
static io_object_t fakeNext(io_iterator_t iterator) { (void)iterator; return ++cursor <= 2 ? cursor : 0; }
static kern_return_t fakeRelease(io_object_t object) { (void)object; return 0; }
static kern_return_t fakeClass(io_object_t object, io_name_t out) {
    strcpy(out, object < 10 ? (wrongClass ? "Unknown" : "IOMobileFramebufferShim") : "AppleARMIODevice"); return 0;
}
static kern_return_t fakeID(io_registry_entry_t object, uint64_t *out) { *out=object+100; return 0; }
static CFTypeRef fakeProperty(io_registry_entry_t object, CFStringRef key, CFAllocatorRef allocator, IOOptionBits options) {
    (void)allocator; (void)options;
    if (CFEqual(key, CFSTR("external"))) {
        if ((object == 1 && externalMarker) || (object == 11 && parentExternal) ||
            ((object == 2 || object == 12) && !duplicate)) return CFRetain(kCFBooleanFalse);
        return NULL; // Even a false-valued external marker must reject the target.
    }
    if (CFEqual(key, CFSTR("IONameMatched")))
        return CFStringCreateWithCString(NULL, object==2 && !duplicate ? "dispext0,t600x" : route, kCFStringEncodingUTF8);
    if (missingSize) return NULL;
    if (CFEqual(key, CFSTR("DisplayWidth"))) return CFNumberCreate(NULL,kCFNumberSInt64Type,&width);
    if (CFEqual(key, CFSTR("DisplayHeight"))) return CFNumberCreate(NULL,kCFNumberSInt64Type,&height);
    return NULL;
}
static kern_return_t fakeParent(io_registry_entry_t object, const io_name_t plane, io_registry_entry_t *out) {
    (void)plane; *out=object+10; return 0;
}
static kern_return_t fakeName(io_registry_entry_t object, io_name_t out) {
    strcpy(out, wrongParent || (object==12 && !duplicate) ? "dispext0" : "disp0"); return 0;
}
static kern_return_t fakeOpen(io_service_t object, task_port_t task, unsigned type, FBRef *out) {
    (void)task; (void)type; ++opened; assert(object==1); *out=(FBRef)(uintptr_t)object; return 0;
}
static kern_return_t fakeGetID(FBRef fb, uint32_t *out) { (void)fb; if (!unwrittenID) *out=framebufferID; return apiError ? KERN_FAILURE : 0; }
static kern_return_t fakeSize(FBRef fb, CGSize *out) { (void)fb; *out=CGSizeMake(apiWidth,apiHeight); return 0; }
int main(void) {
    API loaded;
    assert(loadAPI(&loaded, false)); assert(setterLookups==0 && !loaded.power);
    missingAPI=true; assert(!loadAPI(&loaded, false)); assert(setterLookups==0); missingAPI=false;
    assert(loadAPI(&loaded, true)); assert(setterLookups==1);
    API api={.open=fakeOpen,.getID=fakeGetID,.getSize=fakeSize}; Panel panel;
    assert(desktopEligible(false));
    displayCount=1; assert(!desktopEligible(false)); assert(desktopEligible(true));
    displayCount=2; duplicateBuiltin=true; assert(!desktopEligible(true)); duplicateBuiltin=false;
    sleeping=true; assert(!desktopEligible(true)); sleeping=false;
    inactive=true; assert(!desktopEligible(true)); inactive=false;
    mirrored=true; assert(!desktopEligible(true)); mirrored=false;
    displayError=true; assert(!desktopEligible(true)); displayError=false;
    displayCount=32; assert(!desktopEligible(true)); displayCount=2;
    const char *accepted[]={"26","26.0","26.12.19","27","27.0.1","27.99.999"};
    for(unsigned i=0;i<sizeof(accepted)/sizeof(*accepted);i++) { os=accepted[i]; assert(findPanel(&api,&panel,0)); }
    const char *rejected[]={"","2","25.9","28.0","270.0","26.","26..1","26.1beta","26.1.2.3"," 27.0"};
    for(unsigned i=0;i<sizeof(rejected)/sizeof(*rejected);i++) { os=rejected[i]; assert(!findPanel(&api,&panel,0)); }
    os="27.0";
    arm=0; assert(!findPanel(&api,&panel,0)); arm=1;
    battery=false; assert(!findPanel(&api,&panel,0)); battery=true;
    const char *routes[]={"disp0,t8103","disp0,t8132","disp0,t600x"};
    for(unsigned i=0;i<3;i++) { route=routes[i]; width=apiWidth=2560+i*100; height=apiHeight=1600+i*100; assert(findPanel(&api,&panel,101)); }
    const char *badRoutes[]={"dispext0,t8132","disp1,t8132","disp0,","disp0,t","disp0,t8132/extra"};
    for(unsigned i=0;i<5;i++) { route=badRoutes[i]; assert(!findPanel(&api,&panel,0)); }
    route="disp0,t8132";
    bool *rejectFlags[]={&duplicate,&externalMarker,&parentExternal,&wrongClass,&wrongParent,&missingSize};
    for(unsigned i=0;i<6;i++) { *rejectFlags[i]=true; opened=0; assert(!findPanel(&api,&panel,101)); assert(opened==0); *rejectFlags[i]=false; }
    assert(!findPanel(&api,&panel,999));
    width=0; assert(!findPanel(&api,&panel,0)); width=apiWidth;
    height=-1; assert(!findPanel(&api,&panel,0)); height=apiHeight;
    apiWidth++; assert(!findPanel(&api,&panel,0)); apiWidth--;
    framebufferID=1; assert(findPanel(&api,&panel,0));
    Hardware nonzero={.api=api,.panel=panel};
    assert(hardwareIdentity(&nonzero));
    framebufferID=2; assert(!hardwareIdentity(&nonzero));
    framebufferID=UINT32_MAX; assert(!findPanel(&api,&panel,0));
    framebufferID=0;
    unwrittenID=true; assert(!findPanel(&api,&panel,0)); unwrittenID=false;
    assert(findPanel(&api,&panel,101)); Hardware hw={.api=api,.panel=panel};
    assert(hardwareIdentity(&hw));
    unwrittenID=true; assert(!hardwareIdentity(&hw)); unwrittenID=false;
    sleeping=true; inactive=true; displayCount=0;
    assert(hardwareIdentity(&hw)); // Restoration must not depend on active CG topology.
    apiError=true; assert(!hardwareIdentity(&hw)); assert(!findPanel(&api,&panel,101)); apiError=false;
    hw.panel.registryID=102; assert(!hardwareIdentity(&hw)); hw.panel.registryID=101;
    parentExternal=true; assert(!hardwareIdentity(&hw)); parentExternal=false;
    framebufferID=1; assert(!hardwareIdentity(&hw)); framebufferID=0;
    apiHeight++; assert(!hardwareIdentity(&hw));
    return 0;
}
