"""Fake IOKit boundary: never reads or writes live display brightness."""
import subprocess
import tempfile
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
class IntelDimmingTests(unittest.TestCase):
    def test_target_and_brightness_recovery(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            source = folder / 'fake.c'
            source.write_text(r'''
#include <CoreGraphics/CoreGraphics.h>
#include <ColorSync/ColorSync.h>
#include <IOKit/graphics/IOGraphicsLib.h>
#include <IOKit/IOKitLib.h>
#include <assert.h>
static bool builtin = true, matches = true;
static float level = .625f;
static unsigned writes;
static uint32_t fakeBuiltin(CGDirectDisplayID d) { return builtin && d == 7; }
static bool fakeCan(CGDirectDisplayID d) { return matches && d == 7; }
static CFUUIDRef fakeUUID(CGDirectDisplayID d) { return CFUUIDCreateFromString(NULL, CFSTR("00000000-0000-0000-0000-000000000007")); }
static int fakeGet(CGDirectDisplayID d, float *v) { *v = level; return 0; }
static int fakeSet(CGDirectDisplayID d, float v) { assert(d == 7); writes++; level = v; return 0; }
#define CGDisplayIsBuiltin fakeBuiltin
#define CGDisplayCreateUUIDFromDisplayID fakeUUID
#define main unusedIntelMain
#include "IntelDimming.c"
#undef main
int main(void) {
    uint32_t display; float original;
    uint64_t token = makeToken(7, .625f);
    assert(decodeToken(token, &display, &original) && display == 7 && original == .625f);
    assert(!decodeToken(makeToken(7, 0), &display, &original));
    assert(!decodeToken(makeToken(7, NAN), &display, &original));
    assert(!decodeToken(makeToken(7, 2), &display, &original));
    assert(!decodeToken(makeToken(0, .5f), &display, &original));
    getBrightness = fakeGet; setBrightness = fakeSet; canBrightness = fakeCan;
    IntelPanel p = {.display = 7, .uuid = fakeUUID(7), .original = .625f};
    assert(intelWrite(&p, 0) && level == 0);
    assert(intelWrite(&p, 1) && level == .625f);
    unsigned previous = writes;
    builtin = false; assert(!intelWrite(&p, 0) && writes == previous);
    builtin = true; matches = false; assert(!intelWrite(&p, 0) && writes == previous);
    matches = true; CFRelease(p.uuid); p.uuid = CFUUIDCreate(NULL); assert(!intelWrite(&p, 1) && writes == previous);
    CFRelease(p.uuid); p.uuid = fakeUUID(7); assert(!intelWrite(&p, 2) && writes == previous);
}
''')
            executable = folder/'test'
            subprocess.run(['xcrun','clang','-I',str(ROOT/'Sources'),str(source),'-framework','CoreGraphics','-framework','IOKit','-framework','CoreFoundation','-o',str(executable)],check=True,capture_output=True)
            subprocess.run([str(executable)],check=True)
