# Physical validation record

This summary retains observed outcomes without raw logs, user quotations,
unique registry identifiers or personal session metadata. Earlier trials below
were limited to **Mac16,13 / macOS 27.0.1**, internal panel **2880×1864**.
The Beta 1.6.13 trials record one observed setup; hardware/OS details were not
re-inventoried for those trials. No result certifies other configurations.

## Bounded panel and keyboard trials

The observer confirmed the internal panel and built-in keyboard backlight were
visibly on before a coordinated ten-second trial. An independent guardian
requested internal-panel OFF and then ON; the combined runner darkened the
keyboard after the OFF acknowledgment and restored its captured nonzero level.
The observer confirmed uninterrupted external output during internal OFF.

A tentative impression that Shift had woken the panel was checked in a repeat
trial. The panel remained dark until the timed restoration despite immediate
Shift input. The observer then confirmed that the external remained visible
during internal ON and the keyboard backlight returned. Both transitions and
input persistence were therefore observed for the bounded experiment.

API acknowledgments and keyboard readbacks supported command execution but were
not treated as proof of physical output. The internal panel remains logically
online, so CoreGraphics online/active flags cannot establish its power state.

## Integrated version 1.4

A separate manual test used the menu-bar application: internal OFF for more than
20 seconds with mouse/Shift input, then restoration using the menu or shortcut.
The observer confirmed continued darkness during input, external continuity in
both directions, and keyboard OFF/ON. The response did not distinguish which
restoration control was used, so this test does not independently verify both.

Read-only inspection supported lifecycle cleanup: panel/keyboard helpers and the
idle-system-sleep assertion existed during OFF; only the app remained after ON,
with its assertion released and keyboard readback nonzero. Preferences were
preserved. This does not establish unlimited-duration operation or recovery
under every failure.

## Version 1.5 without an external display

With the lid open and external display disconnected, the observer used Turn
Off, inspected the warning and current recovery shortcut, accepted with warning
suppression unchecked, waited through the requested OFF interval and restored
using the configured shortcut. The warning, continued darkness and return of
the panel and keyboard were confirmed.

Login auto-off remains external-required. Intentionally starting without an
external does not disable recovery if an external is later attached and lost.

## Beta 1.6.13 (build 33): disconnect and sleep/wake recovery — 2026-10-18

These were user-controlled physical trials of the installed release, not an
unreleased development build. The lid remained open. Automatic update checks
and installs were enabled; automatic OFF after login was disabled.

| Trial | Physical observation | Read-only lifecycle evidence |
| --- | --- | --- |
| OFF baseline with external connected | After Turn Off and a 15-second observation with pointer movement and Shift input, the internal screen stayed dark, the external stayed visible and keyboard backlight was off. | One app, one panel helper and one keyboard helper were running before disconnect. |
| Disconnect external while OFF | Internal screen and keyboard backlight returned automatically within a few seconds of unplugging the external connection. No error was reported; no recovery shortcut was needed. | After recovery, one app remained and both helper counts were zero. |
| Explicit sleep while OFF, then wake | After reconnecting the external monitor and starting a fresh OFF session, explicit Apple-menu Sleep was followed by a 15-second wait and keyboard wake. Both screens and keyboard backlight returned, stayed on during the requested 15-second observation, and no error was reported. | After wake recovery, one app remained and both helper counts were zero. |

The observer established physical visibility. Process counts establish helper
cleanup only; they do not measure panel power, exact restoration latency,
keyboard brightness equality or assertion release. No installed bundle or
settings were changed by the checks. Optional status feedback merged after
1.6.13 was not part of these physical trials.

### Live update deferral: pending until the next planned release

The installed version and latest signed-feed item were both **1.6.13 (33)**.
There was no newer update candidate, so no live installation or relaunch deferral
was exercised during OFF or recovery. An up-to-date result is not proof of
installation deferral. Keep this trial pending until the next planned signed
release; do not publish a release solely for these observations.

The targeted hardware-free run passed 17 tests across the update policy,
panel-session and Sparkle-adapter suites. It covers OFF/recovery/live-helper
installation gates, repeated restoration failures retaining ownership, safe
retry after recovery, and delegate wiring. These results are automated evidence,
not a physical Sparkle installation trial. A future live trial must observe
update behavior during OFF and recovery, then a safe upgrade after restoration,
including preserved settings and launch path. Recovery must not be deliberately
broken or helpers killed merely to prolong the test window.

## Beta 1.8.0 (build 35): Apple Silicon OFF/ON and statistics — 2026-10-20

A user-controlled physical trial used the published Apple Silicon release,
installed in place of the Rosetta development preview. Read-only installation
checks confirmed version/build, arm64 executables, a single running app and
unchanged existing preferences. No automated display switching was performed.

The user reported the following results after an approximately two-minute OFF
session with an external monitor connected:

| Check | User-observed result |
| --- | --- |
| External monitor during internal OFF and ON | Stayed visible; no blackout reported. |
| Internal display restoration | Returned after ON. |
| Built-in keyboard backlight restoration | Returned after ON. |
| About statistics during the OFF interval | Added approximately two minutes. |
| About statistics after ON | Stopped increasing. |

This validates the observed OFF/ON and duration-accounting cycle on this one
Apple Silicon setup. It is not a cross-model or cross-OS compatibility claim.
The report did not independently confirm each of the four calendar totals,
precise keyboard brightness equality, input resistance, persistence across
relaunch, or measured energy savings. Energy estimates remain approximate.
Sleep, disconnect, failure recovery and update installation were not exercised
in this trial; earlier records retain their original version-specific scope.

At the time of this 1.8.0 trial, native Intel behavior remained physically
unverified. The later 1.8.2 Sonoma trial below adds limited native Intel evidence;
it does not validate other models, Monterey operation, external-monitor
continuity or login behavior. Intel uses backlight dimming, not panel power-off.
Neither this Apple Silicon trial nor the earlier Rosetta observation establishes
native Intel behavior. See [ID-009](../specs/ID-009.md) and
[ID-010](../specs/ID-010.md).

## Remaining limits

The explicit sleep/wake and external-disconnect cases above passed on one
setup. Login, reboot, lid-closure sleep, physical failure recovery and live update
deferral remain unvalidated by these trials. Fake-process coverage of recovery
and policy rules is not equivalent to physical observation. Driver stalls or
scheduler delays can postpone restoration. Public support must remain bounded
by the exact guards until additional configurations are deliberately validated.

Source version 1.5.4 adds import/CI preparation without hardware-logic changes;
it does not claim a new physical trial. Automated validation must never perform
live OFF/ON. Coordinate future hardware trials after relevant changes.

## Native Intel Sonoma trial — beta 1.8.2

On a 13-inch Early 2015 MacBook Pro running macOS Sonoma, the user confirmed
that dimming and restoring the built-in display worked and that the built-in
keyboard backlight restored. Launch at login was explicitly not tested.
The OS patch version was not supplied. No broader model/OS compatibility,
external-monitor continuity, sleep/disconnect/failure recovery or update-install
validation is inferred from this report. Successful Monterey operation remains
pending after the earlier keyboard-preparation failure.

The Intel Check for Updates action displayed the disconnected-service alert;
that build intentionally omitted Sparkle. ID-006 addresses this separately.

## Beta 1.8.5 basic-operation correction

Basic operation of 1.8.5 was observer-confirmed on one M4 setup after the
1.8.4 preflight rejection. This is limited evidence for the framebuffer-identity
correction, not broad M4 compatibility or a new restoration, sleep, disconnect,
lid or helper-failure recovery trial. Hardware-free checks remain distinct
from physical observation.
