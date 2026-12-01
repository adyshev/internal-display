# Boot and forced-termination recovery audit

## Required outcome and current boundary

The desired requirement is a lit built-in panel at boot even if Internal Display never launches. Application code alone cannot currently establish this absolute hardware property. The panel power backend uses a private driver API without a documented boot-reset contract. Treat boot recovery as unvalidated, not guaranteed by session ownership or by a successful ON return code.

No OFF state, panel identity or prior-session power command is persisted. No launch daemon, NVRAM write, persistent display arrangement or saved brightness-zero fallback is installed. Without the app running, it cannot originate an OFF request; this does not prove what a driver preserves across a warm reboot.

## Failure cases

| Case | Implemented response | Evidence/limit |
| --- | --- | --- |
| Normal quit / system shutdown notification | Cancel startup OFF, restore panel and keyboard, retain unfinished writers; shutdown latches new OFF disabled | Synthetic delegate/protocol tests; physical reboot pending |
| Main app crashes or receives SIGKILL | Surviving helpers see pipe EOF and restore independently | Synthetic parent-death and real protocol tests; requires surviving helpers |
| Main app hangs | Helpers stop receiving renewals and restore after lease expiry | Fake hardware callbacks; driver stalls can delay execution |
| Panel helper exits unexpectedly | Surviving parent attempts targeted ON fallback | Fake helper tests; requires live parent and valid driver identity |
| Handled helper signals | Helper exits through restoration | Fake callback tests |
| All recovery processes killed / kernel crash / power loss | No user-space cleanup can execute | OS/driver/firmware boot behavior unvalidated; no absolute guarantee |
| New manual or updater launch | No prior OFF replay and no login auto-OFF | Startup policy and updater marker tests |
| Genuine login launch | Only after successful initialization, working recovery shortcut, active completed console login, both preferences and an external display; shared turnOff coordinator | All policy combinations plus delegate rejection tests; physical login pending |

A cancelled system shutdown leaves OFF disabled for that process. Relaunch after recovery to start a new session. Recovery and normal shutdown never require a server or an updater.

## Coordinated physical acceptance matrix (not executed)

For macOS 26 and 27 on each supported hardware family, record observations of internal-panel visibility, external continuity and keyboard restoration. Do not infer them from API success. Include normal restart/logout with app login disabled, restart with login enabled but auto-OFF disabled, and login with both options enabled (panel visible before app readiness, followed only by the normal OFF path). Include app-only force quit and helper-failure recovery under observation. Record boot visibility with the application absent from startup. Catastrophic failure cases require a separately agreed safe test procedure; routine validation never deliberately crashes the OS or interrupts power.

Do not describe the absolute boot requirement as satisfied until platform evidence and the physical matrix establish the claimed scope. A startup recovery agent would not prove visibility before it runs and is not a substitute for this requirement.

## Platform references

- [Apple: window server session properties](https://developer.apple.com/documentation/coregraphics/window-server-session-properties)
- [Apple: CGSessionCopyCurrentDictionary](https://developer.apple.com/documentation/coregraphics/cgsessioncopycurrentdictionary())

## Local validation evidence

The startup/shutdown revision passed 184 hardware-free tests (2 intentional skips) before integration with the later main branch. Current-head CI validates the combined revision, including the newly merged report infrastructure. Fresh build, read-only eligibility, source-export and specification/changelog checks pass. None of these results is physical reboot validation.

Historically, Beta 1.6.6 integrated the private report endpoint and privacy notice; that reporting system is retired in current source (ID-005). Beta 1.6.7 adds the readiness gates without changing panel-helper power APIs. Physical login/reboot acceptance remains pending.
