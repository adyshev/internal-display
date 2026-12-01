# Internal Display

Read CONTEXT.md then README.md. Use Sources/ for production and tests/ for hardware-free regressions.

- Target only built-in display/keyboard. No global display sleep, persistent display configuration, firmware, fan or thermal changes.
- Preserve session-scoped identity and restoration on quit, sleep, external disconnect, parent/helper failure. Startup options remain opt-in. Never silently replace Apple Silicon panel OFF with brightness dimming.
- Physical behavior requires a coordinated human trial; API success is not evidence. Automated validation: make test, fresh builds, read-only --check only. Never launch two installed app copies or kill restoring helpers.
- Preserve settings, bundle identity and registered login path when installing. Network access/payment never gates recovery.
- No usage telemetry or automatic diagnostics. Report a bug is a fixed external GitHub link; public reports require account/visibility disclosure. Do not request or publish personal information, raw logs, personal paths, unique identifiers or private screenshots. Do not copy user-submitted free text into AI.
- The app source is MIT in adyshev/internal-display. Keep third-party notices and reviewed image provenance. The old private archive/history/reports are not imported.
- All changes use a task branch and PR to main; never push/merge locally onto main or force-push. Review final diff and require passing current-head checks, then exact-main CI before publication/deployment. Public PRs use isolated hosted runners with read-only permissions and no signing credentials.
- Follow docs/SPEC-DRIVEN-DEVELOPMENT.md; keep specs/index.json and docs/DEPENDENCIES.md accurate. Ordinary PRs retain version/build and update UNRELEASED.md. Approved release PRs declare release-plan.json, version/build and CHANGELOG; immutable versioned beta artifacts only after exact-commit CI.
- Until stable, focus on free beta, compatibility, privacy and safe automatic updates. No pricing/checkout/App Store expansion in routine tasks. Preserve update deferral while OFF/recovery and distinguish update relaunch from login.
- Before push, run python3 scripts/check-source-export.py and manually review source/metadata. Narrow hygiene checks do not prove absence of all sensitive content.

## Enforced main protection

All changes must use PRs and passing current-head app-ci; no direct pushes, force pushes or deletion. A separate code-owner review rule requires maintainer approval and dismisses stale approvals. Only adyshev has a PR-only review exception for maintainer-authored PRs (Codex uses this same account). Never use that exception for an outside-authored PR: submit a current-head approving review as adyshev first. The exception never bypasses PR-only or CI rules. New pushes require fresh checks and outside approvals.
