# Internal Display — current source context

Read this file, then README.md. This is the clean public application source repository, licensed under MIT. The prior private repository is retained privately; its Git history, old reports, diagnostics and CI logs are not imported.

Production is in Sources/, hardware-free regression tests in tests/. Only built-in display/keyboard may be targeted. Preserve targeted session identity, lease-based helper recovery and restoration on quit, sleep, disconnect and parent/helper failure. Never substitute brightness dimming for panel power on Apple Silicon; Intel explicitly uses brightness dimming.

Current downloaded release is 1.8.5 (40); this source import includes unreleased removal of the custom reporting form, upload and retry system. Report a bug opens a fixed public GitHub issue form without collecting or prefilling diagnostics. Keep existing 1.8.5 download/update artifacts immutable. The new public signing environment is not yet configured; see docs/SERVICE-CONNECTION.md.

Apple Silicon eligibility is portable macOS 26/27 with unique internal driver route and consistent geometry. Intel requires macOS Monterey 12+ and built-in capability checks. Runtime eligibility is not universal physical validation. See specs/ID-001.md and docs/TRIAL-RECORD.md.

Startup settings are opt-in; ordinary/manual or update launch never reapplies an OFF state. Preserve settings and registered login paths. Run make test, build into a fresh directory and use read-only --check. Never run hardware power trials automatically or launch competing copies.

All changes use task branches and GitHub PRs to main. Review final diff/current-head checks before merge; exact-main checks precede release. Source import is not a consumer release. Public contributors use isolated hosted macOS CI, never private self-hosted runners or deployment secrets. Specs, dependency map and UNRELEASED must match changes.

The website is https://display.heet.me and the public source/bugs are https://github.com/adyshev/internal-display. App usage telemetry and automatic diagnostic sharing remain absent. Public issues require a GitHub account and must not contain personal information, raw logs or unique identifiers. No raw user report content is sent to AI.
