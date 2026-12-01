# Privacy

Internal Display has no usage telemetry and sends no automatic diagnostic reports. Display-off statistics and preferences remain on the Mac. Display recovery works offline.

## Public bug reports

Report a bug opens a fixed GitHub issue-form URL in the default browser. Opening it does not collect or prefill system information. Submitting requires a GitHub account; the issue, profile identity and subsequent comments are public. Users manually choose the technical details they share. Never post personal information, raw logs, personal paths, serial numbers, unique device identifiers or private screenshots. Do not send user-written report content to AI as part of triage.

GitHub processes account, website and network data under its own privacy statement: https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement . A public issue form is not an anonymous or private support channel. For sensitive findings, follow SECURITY.md and the product website's contact guidance.

## Retired service

The custom native form, private diagnostic intake and persistent retry queue are removed from this source. Existing 1.8.5 binaries have not been rewritten. Their previously accepted records remain governed by the prior private intake's bounded retention; they are not published with the source or copied into public issues. Retirement stops new acceptance and delivery while retaining only required expiry cleanup. No report payloads, credentials or database state are included in this repository.

## Updates and website

Optional update checks/downloads use the signed beta feed. The host necessarily receives network request metadata; app statistics and bug-report text are not attached. Installation/relaunch defers while a display session or recovery is active. Existing published feeds and privacy behavior remain unchanged by source publication.

The product website has separate website-only statistics and contact disclosures. This document does not claim that GitHub, website hosting or networking collect no data. macOS may separately process crash reports according to the user's system settings.
