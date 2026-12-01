> Current Intel releases require Monterey 12.0+. Beta 1.8.3 connects a separate
> signed updater feed. The original preview instructions below are historical;
> current physical evidence is in TRIAL-RECORD.md and ID-010.

# Intel local preview — not a release

Current menu labels are **Turn Off** and **Turn On**, matching Apple Silicon.
There is no Intel/Rosetta preview banner; the older Dim/Restore labels below are
historical. Intel still uses brightness dimming, as explained in About and the
no-external warning. Rosetta build and hardware-trial opt-ins remain mandatory.

Build with `ID_BUILD_ARCH=x86_64 bash build.sh <fresh-output-directory>`.
The UI is shared with Apple Silicon. The Intel build explicitly labels the
operation as dimming and physical compatibility as unverified. macOS 13 is the
compile-time minimum, not a verified support matrix. The beta version/build is
unchanged; do not distribute this as a versioned consumer release.

The Intel helper requires native Intel portable hardware, one built-in display,
working DisplayServices brightness capabilities and stable display identity.
Rosetta, missing capabilities and ambiguous configurations are rejected. No
mirroring or external brightness API is used. DisplayServices is private API.
The built-in keyboard still requires the existing CoreBrightness capability and
identity checks; no unsupported keyboard silently bypasses preparation.

The production updater is disabled in the Intel bundle. Do not replace a working
installation on another architecture, register a temporary path as a login item,
or run two copies. To test an existing installation, preserve its registered path
and preferences; use Quit and wait for both helpers to finish before replacement.
Linux cannot validate these macOS APIs. No Intel hardware validation is claimed.

## Coordinated physical trial

1. Open the lid; enable both internal screen and keyboard brightness; connect an
   external monitor. Note initial brightness visually. Keep the recovery shortcut.
2. Run read-only `InternalDisplay --check` from the bundle first. A rejection is a
   compatibility result, not permission to weaken its guard.
3. Use Dim Built-in Display. Observe the external throughout, and both the built-in
   panel and keyboard. Check keyboard input and pointer movement. Do not infer
   darkness from API acknowledgements or the app's icon.
4. Restore Brightness. Verify original panel and keyboard brightness, without an
   external blackout. Repeat using the configured shortcut.
5. Test Quit, explicit sleep/wake and external disconnect separately. All must
   restore. If automatic brightness or brightness keys override dimming, this
   preview ends the session and restores rather than changing auto-brightness.
6. Test deliberately headless use only after normal restoration succeeds. The
   existing shortcut warning applies. Reconnect the external if recovery fails.
7. Independently test process failure/lease recovery with a supervised bounded
   procedure; do not treat normal Quit as proof of crash recovery.

Statistics counts acknowledged sessions. Intel labels duration as dimmed time.
Optional reference energy estimates are illustrative, not a hardware wattmeter.

## Rosetta UI preview

Build using `ID_BUILD_ARCH=x86_64 ID_ROSETTA_TESTING=1 bash build.sh <fresh-output>`.
This explicit development build accepts Rosetta while retaining built-in targeting
and all recovery guards. Startup dimming is disabled. Manual dimming is refused
unless the app is deliberately relaunched with `--enable-rosetta-dimming` for a
coordinated physical trial. The normal Intel build still rejects translation.
Rosetta validates translated software on ARM hardware, not Intel drivers/panels.

Local evidence: Both
x86_64 helpers passed --check. Panel and keyboard preparation emitted READY;
closing the input before activation ended both successfully without an OFF
command. The x86_64 app launched at the preserved installation path; Settings
was inspected. The later dimming trial is recorded below.

Statistics was inspected in the running translated application: native layout,
automatic estimate, no selection controls/source links, dimmed-time label, and
no unused bottom region. The app delegate Rosetta test confirmed both manual
and login dimming are blocked in UI-only mode before any helper is created.

## User-observed Rosetta trial — 2026-10-20

The user reported that the manual dim/restore trial worked: the external monitor
stayed visible and keyboard brightness returned. This observation applies to the
x86_64 Rosetta development build on the current Apple Silicon Mac. It is not
physical validation of Intel MacBook hardware or Intel display drivers.

No independent power measurement, exact timing, or crash/sleep/disconnect trial
was reported in this observation. Those scenarios retain their prior validation
status. No commit, release or website publication was made for this local trial.


## Older-macOS support in beta 1.8.1 (36)

Intel deployment minimum is 10.15.7; Big Sur 11.x and Monterey 12.x are within
the build range, not physically validated configurations. The published 1.8.0
DMG still requires 13+. The 1.8.1 Intel build excludes Sparkle (pinned framework minimum
12), retains identical built-in targeting/keyboard restoration guards, and uses
older equivalent IOKit default-port and fallback-icon APIs.

Before 13, in-app login registration and automatic dimming after login are
unavailable. Settings explains this; manual addition through System Preferences
can launch the app without dimming. Existing saved preferences are not cleared.
The historical Report Issue schema mapped older OS versions to `unknown`; this was not evidence of failed OS detection. That custom report schema is retired in current source (ID-005).

First trial on Monterey 12.7.6: launch and inspect Settings/About without dimming;
then run the read-only helper checks. Only after both pass, coordinate manual
Dim/Restore with an external display attached, observe the external continuously,
and check keyboard brightness restoration and statistics. Stop on any guard error;
do not bypass it. Catalina and Big Sur need their own physical trials.

Local preparation evidence (2026-10-28): 221 hardware-free tests passed (one
opt-in check skipped), including Catalina API typechecking and strict Intel/ARM
packaging profiles. Fresh Intel and Apple Silicon builds completed. All three
Intel executables declare minimum macOS 10.15.7; the main executable has no
Sparkle dependency and uses weak ServiceManagement linkage. Native Intel identity
still rejects translated execution. The Apple Silicon read-only eligibility
check was rejected in the current setup, as was the installed 1.8.0 baseline;
this is not a new physical validation or evidence of successful panel control.
No live display/keyboard changes were performed. Native Intel startup, older OS
rendering and coordinated dim/restore trials remain pending.
