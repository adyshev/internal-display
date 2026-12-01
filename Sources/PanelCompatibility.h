/* Pure fail-closed policy; no hardware access and no display identifiers logged. */
#ifndef PANEL_COMPATIBILITY_H
#define PANEL_COMPATIBILITY_H
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

static bool supportedOS(const char *version) {
    if (!version || (strncmp(version, "26", 2) && strncmp(version, "27", 2))) return false;
    const char *p = version + 2;
    if (!*p) return true;
    unsigned components = 0;
    while (*p) {
        if (*p++ != '.' || ++components > 2 || *p < '0' || *p > '9') return false;
        while (*p >= '0' && *p <= '9') ++p;
    }
    return true;
}
static bool internalRoute(const char *match, const char *parent, const char *parentClass,
                          bool serviceExternal, bool parentExternal) {
    if (!match || strncmp(match, "disp0,t", 7) || !match[7] ||
        strcmp(parent, "disp0") || strcmp(parentClass, "AppleARMIODevice") ||
        serviceExternal || parentExternal) return false;
    // Driver chip suffixes are capabilities, not an allowlist of Mac models.
    for (const char *p = match + 7; *p; ++p)
        if (!((*p >= '0' && *p <= '9') || (*p >= 'a' && *p <= 'z'))) return false;
    return true;
}
static bool validDimensions(int64_t width, int64_t height) {
    return width > 0 && height > 0 && width <= INT32_MAX && height <= INT32_MAX;
}
static bool uniquePanel(unsigned candidates, uint64_t found, uint64_t required) {
    return candidates == 1 && found && (!required || required == found);
}
#endif
