#!/bin/bash
set -euo pipefail

source_dir=$(cd -- "$(dirname -- "$0")" && pwd)
architecture=${ID_BUILD_ARCH:-arm64}
case "$architecture" in
    arm64) target=arm64-apple-macos26.0; panel_source=PanelPower.c ;;
    x86_64) target=x86_64-apple-macos12.0; panel_source=IntelDimming.c ;;
    *) echo "Unsupported build architecture" >&2; exit 1 ;;
esac
swift_flags=()
panel_flags=()
if [[ "${ID_ROSETTA_TESTING:-0}" == 1 ]]; then
    [[ "$architecture" == x86_64 ]] || { echo "Rosetta preview requires x86_64" >&2; exit 1; }
    swift_flags=(-D ROSETTA_TESTING)
    panel_flags=(-D ID_ROSETTA_TESTING=1)
fi
output_dir=${1:-"$source_dir/build"}
mkdir -p "$output_dir"
output_dir=$(cd -- "$output_dir" && pwd)
app="$output_dir/Internal Display.app"
if [[ -e "$app" ]]; then
    echo "Output already exists: $app. Choose a new output directory." >&2
    exit 1
fi
python3 "$source_dir/scripts/fetch-sparkle.py"
sparkle="$source_dir/build/dependencies/sparkle-2.10.0"
sparkle_flags=(-F "$sparkle" -framework Sparkle -Xlinker -rpath -Xlinker @executable_path/../Frameworks)
/usr/bin/plutil -lint "$source_dir/Resources/Info.plist" "$source_dir/Resources/PrivacyInfo.xcprivacy" >/dev/null
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources" "$app/Contents/Frameworks"
cache=$(mktemp -d "${TMPDIR:-/tmp}/internal-display-swift.XXXXXX")
trap 'rm -rf "$cache"' EXIT
xcrun swiftc ${swift_flags[@]+"${swift_flags[@]}"} -target "$target" -swift-version 5 -O -module-cache-path "$cache" \
    -framework AppKit -framework Carbon -framework ServiceManagement \
    ${sparkle_flags[@]+"${sparkle_flags[@]}"} \
    "$source_dir/Sources/LoginSupport.swift" "$source_dir/Sources/DisplayControl.swift" "$source_dir/Sources/PanelPowerSession.swift" "$source_dir/Sources/Preferences.swift" "$source_dir/Sources/WarningPanel.swift" "$source_dir/Sources/UpdatePolicy.swift" \
    "$source_dir/Sources/BetaUpdater.swift" "$source_dir/Sources/ServiceURL.swift" "$source_dir/Sources/KeyboardPreparation.swift" "$source_dir/Sources/BugReporting.swift" \
    "$source_dir/Sources/DisplayStatistics.swift" "$source_dir/Sources/StatisticsWindow.swift" \
    "$source_dir/Sources/main.swift" \
    -o "$app/Contents/MacOS/InternalDisplay"
xcrun clang -target "$target" -fobjc-arc -framework Foundation "$source_dir/Sources/KeyboardBacklight.m" \
    -o "$app/Contents/MacOS/KeyboardBacklight"
xcrun clang ${panel_flags[@]+"${panel_flags[@]}"} -target "$target" -std=c11 -Wall -Wextra -framework ColorSync -framework CoreFoundation -framework CoreGraphics -framework IOKit \
    "$source_dir/Sources/$panel_source" -o "$app/Contents/MacOS/PanelPower"
cp "$source_dir/Resources/Info.plist" "$app/Contents/Info.plist"
if [[ "$architecture" == x86_64 ]]; then
    /usr/libexec/PlistBuddy -c "Set :LSMinimumSystemVersion 12.0" "$app/Contents/Info.plist"
    /usr/libexec/PlistBuddy -c "Set :SUFeedURL https://updates.display.heet.me/updates/beta/intel/appcast.xml" "$app/Contents/Info.plist"
fi
if [[ "${ID_ROSETTA_TESTING:-0}" == 1 ]]; then
    /usr/libexec/PlistBuddy -c "Set :IDUpdateDistributionReady false" "$app/Contents/Info.plist"
fi
cp "$source_dir/Resources/PrivacyInfo.xcprivacy" "$app/Contents/Resources/PrivacyInfo.xcprivacy"
ditto "$sparkle/Sparkle.framework" "$app/Contents/Frameworks/Sparkle.framework"
cp "$source_dir/LICENSE" "$app/Contents/Resources/LICENSE"
cp "$source_dir/THIRD-PARTY-NOTICES.md" "$app/Contents/Resources/THIRD-PARTY-NOTICES.md"
cp "$source_dir/Dependencies/Sparkle-LICENSE.txt" "$app/Contents/Resources/Sparkle-LICENSE.txt"
# Generate the full-resolution system icon from original, auditable vector source.
xcrun swiftc -swift-version 5 -module-cache-path "$cache" -framework AppKit \
    "$source_dir/scripts/render-app-icon.swift" -o "$cache/render-app-icon"
"$cache/render-app-icon" "$cache/AppIcon.iconset"
/usr/bin/iconutil -c icns "$cache/AppIcon.iconset" -o "$app/Contents/Resources/AppIcon.icns"
# Sign nested executables before the outer bundle. This remains a local ad-hoc
# build; no Developer ID identity, entitlements or notarization are implied.
for helper in KeyboardBacklight PanelPower; do
    /usr/bin/codesign --force --sign - "$app/Contents/MacOS/$helper"
done
/usr/bin/codesign --force --sign - "$app"
/usr/bin/codesign --verify --deep --strict "$app"
echo "$app"
