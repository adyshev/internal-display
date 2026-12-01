# Idle-performance audit

## Scope

Local inspection and read-only process counters; no display power changes,
new app instance, telemetry or user preference edits. CPU sampling is a short
observation, not an energy certification. OFF and physical disconnect trials
remain user-coordinated work.

## Timer and UI inventory

- AppDelegate maintenance: every two seconds; now allows 0.2-second tolerance
  for OS coalescing. Handles startup eligibility, keyboard leases, update gates
  and hourly report expiry. It does not initiate an update network check each tick.
- PanelPowerSession: 100 ms polling only during an active session; heartbeat
  every two seconds. Cleared on restoration and retained recovery ownership on
  failure. Timing is unchanged because independent safety leases depend on it.
- Panel and keyboard helpers: independent input/lease monitoring while owned.
  No helper is started by settings or feedback.
- Settings: reused AppKit window; no animation or independent periodic timer.
- Status feedback: transition-driven, one cancelable four-second dismissal;
  replacement and disabling cancel pending dismissal and release the panel.
  No repeated messages on maintenance refreshes, network or notification service.
- Sparkle retains its own configured update schedule. No app usage statistics.

## Validation

- Installed Beta 1.6.13, read-only process sample over 20 seconds: 0.12 CPU
  seconds (approximately 0.6% of one core), resident memory 52,992 to 53,008 KiB.
  This is a baseline for the installed release, not a measurement of new OFF
  behavior or an isolated battery benchmark. Other development work was running.
- Feedback policy is exercised through 1,000 repeated identical states without
  repeated messages. Hardware-free AppKit checks replace a pending message,
  wait across the old expiry, verify the replacement survives, verify its own
  expiry, then create/dismiss 50 messages without retaining a panel.
- Existing Settings layout checks cover content fitting after adding the option;
  opening Settings starts no helpers and writes no preferences.
- Full regression suite and fresh build results are recorded in the PR.

No continuous animation, unbounded UI accumulation or new recurring feedback
timer was found. A longer controlled CPU/wakeup comparison during real OFF,
sleep and docking requires a separate user-observed hardware trial.
