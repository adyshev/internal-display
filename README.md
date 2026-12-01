<div align="center">

# Internal Display

### Control your MacBook’s built-in display.

A native macOS menu bar app for your MacBook’s built-in display and keyboard backlight.<br>
Keep your external workspace visible while long tasks carry on.

**[Download the free beta](https://display.heet.me)** · **[Website & guide](https://display.heet.me)** · **[Report a bug](https://github.com/adyshev/internal-display/issues/new?template=bug_report.yml)**

macOS · Apple Silicon & Intel · MIT · No usage telemetry

</div>

<table>
<tr><th>Make it yours</th><th>See your screen-off time</th></tr>
<tr><td width="50%" valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/window-settings-dark.png">
  <img src="docs/images/window-settings-light.png" alt="Native Settings window with opt-in login options and a configurable recovery shortcut" width="440">
</picture>
</td><td width="50%" valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/window-statistics-dark.png">
  <img src="docs/images/window-statistics-light.png" alt="About window showing local screen-off duration statistics and approximate energy estimates" width="440">
</picture>
</td></tr>
</table>

<sub>Native interface renders with synthetic settings and statistics. Statistics preview shows version 1.8.0; energy figures are illustrative estimates. [Image provenance](docs/ASSETS.md).</sub>

## One menu. One shortcut.

Choose **Turn Off** from the menu bar, then **Turn On** when you need the built-in screen again. Your external display keeps its desktop layout; windows are not moved. The built-in screen also stays in the desktop layout, so windows and the pointer can still move onto its dark area.

- **Built-in controls only.** Targets the internal display and keyboard backlight, with strict device checks.
- **A shortcut within reach.** The default is **⌃⌥⇧⌘B** — Control–Option–Shift–Command–B. Customize it in Settings.
- **Your choice at startup.** Launch at login and automatic turn-off after login are separate options, both off by default. Automatic turn-off requires an active external display.
- **Local statistics.** See session duration and approximate energy estimates in About. Statistics stay on your Mac.
- **Updates around your work.** Beta updates defer installation and relaunch while a display session or recovery is active.

## Choose your build

| Mac | macOS | Built-in display behavior |
| --- | --- | --- |
| Apple Silicon MacBook | 26.x or 27.x | Targeted panel power off, subject to supported internal driver and geometry checks |
| Intel MacBook — experimental | Monterey 12.0 or newer | Brightness dimming; the panel remains powered |

These are eligibility requirements, not a promise of physical compatibility with every model. Ambiguous or unsupported device layouts are rejected; Apple Silicon mirroring is unsupported. Panel and keyboard control use private Apple APIs.

Physical testing covers limited setups. Apple Silicon OFF/ON and recovery observations and a native Intel Sonoma dim/restore trial are recorded in the [trial record](docs/TRIAL-RECORD.md). Successful Intel Monterey operation remains unverified. Basic operation of 1.8.5 was observer-confirmed on one M4 setup; broader OFF/ON and recovery validation remains limited. Software tests and API return codes do not establish physical behavior.

## Get started

1. Download the build for your Mac from **[display.heet.me](https://display.heet.me)** and follow the website’s installation instructions.
2. Keep one installed copy at a stable location, especially if you enable Launch at login. Quit an older copy before opening another.
3. Check your recovery shortcut in Settings, then choose **Turn Off** from the menu bar.

The current downloadable beta is **1.8.5** and is **not notarized by Apple**. Check the website for current release details and checksums. This repository also contains unreleased changes; source publication does not replace the existing download or update artifacts. See [UNRELEASED.md](UNRELEASED.md).

## Recovery and limits

Use **Turn On** or your configured shortcut to restore the display and captured keyboard brightness. Ordinary mouse movement and unrelated keys are not recovery controls. Turning off without an external display requires a registered shortcut and shows a warning by default.

Changes are session-scoped. Quit, sleep, session changes and loss of an external display previously observed during the session request restoration. Independent helpers also request restoration after parent failure or lease expiry. No saved OFF state is reapplied on a normal launch. Driver stalls can delay recovery; strict guards do not guarantee physical restoration.

The app prevents idle system sleep during a session, but **does not override lid sleep, manual sleep, logout or reboot**. It does not lock your Mac, provide remote connectivity, change thermal controls or alter persistent display configuration. Keep your Mac ventilated and use macOS Lock Screen when needed. Recovery works independently of network access.

## Privacy and bugs

There is no usage telemetry or automatic diagnostic sharing. This source replaces the legacy report form with **Report a bug**, which opens a fixed GitHub issue-form link without collecting or prefilling your environment. Existing 1.8.5 downloads still contain the legacy reporting interface; this change has not shipped in those binaries.

[Bug reports](https://github.com/adyshev/internal-display/issues/new?template=bug_report.yml) require a GitHub account. Your issue and account identity are public, and discussion happens on GitHub. Share only the requested technical details. **Do not post personal information, raw logs, personal paths, serial numbers, unique device identifiers or private screenshots.** Reports are not automatically submitted or sent to AI. See [SECURITY.md](SECURITY.md) for sensitive findings.

## Build from source

Requires macOS with Apple’s Swift/C command-line tools, Python 3 and Node.js 24+. The build fetches the pinned Sparkle dependency and creates a locally ad-hoc-signed app. Use a fresh output directory:

```sh
make test
bash build.sh build/local-arm64
"build/local-arm64/Internal Display.app/Contents/MacOS/InternalDisplay" --check
```

For Intel, build separately:

```sh
ID_BUILD_ARCH=x86_64 bash build.sh build/local-intel
"build/local-intel/Internal Display.app/Contents/MacOS/InternalDisplay" --check
```

`--check` is read-only; add `--allow-no-external` when no external display is connected. It does not call a panel power setter. Do not launch a test build alongside an installed copy or run live display transitions as automated validation. Hardware trials require a human observer. `Sources/` contains the app, `tests/` hardware-free regression tests. Diagnostic research remains outside this public source snapshot.

## Contribute

Bug fixes, compatibility findings and focused improvements are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) for specifications, safe validation and the PR workflow. Preserve the targeting and restoration guarantees when making changes.

[MIT licensed](LICENSE) · [Third-party notices](THIRD-PARTY-NOTICES.md) · [Changelog](CHANGELOG.md)
