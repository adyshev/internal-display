# Development history

This is a sanitized technical summary. The initial GitHub import starts from a
source snapshot and does not publish earlier private repository history or
personal diagnostic artifacts.

- **Early display configuration backend:** targeted built-in display changes
  were session-scoped, but changing topology blanked the external display.
  User-activity requests and delayed wake schedules did not remove the blackout.
- **Fade experiments:** zero-duration fade configuration and fade reservation
  were unsupported on the tested configuration, returning error 1006.
- **Cursor refresh:** restored external output without physical mouse movement,
  but a blackout lasting several seconds remained. This was not a complete fix.
- **1.4:** replaced topology changes with strictly targeted internal-panel power
  control. Independent panel and keyboard helpers add renewal leases, EOF/signal
  restoration and explicit recovery ownership. Coordinated trials confirmed
  external continuity, internal OFF/ON and keyboard restoration.
- **1.5.0:** added manual OFF without an external display, guarded by a registered
  recovery shortcut and optional warning. Login auto-off still requires an
  external display. The no-external warning and shortcut recovery were physically
  confirmed on the supported configuration.
- **1.5.1–1.5.3:** added neutral About copy, bundle/privacy resources and a native
  no-external warning with a prominent shortcut and centered buttons. These UI
  changes did not replace the panel-power mechanism.
- **1.5.4 (build 17):** prepares a sanitized initial GitHub import and CI, with no
  panel or keyboard logic change. This is source preparation, not a published
  consumer release or an installation on the reader's device.

See [current handoff](../CONTEXT.md), [trial record](TRIAL-RECORD.md) and
[release policy](RELEASE-PIPELINE.md) for current constraints and pending work.
