# About bug reporting release implementation plan

**Goal:** Ship Report Issue in About using the website GitHub form.
**Architecture:** Native AppKit button with injected URL opener for hardware-free coverage; existing fixed BugReporting URL.
**Spec:** ../specs/2026-12-01-about-github-release-design.md

- [ ] Add an offline About test: find Report Issue, trigger it twice with a fake browser opener, assert exact fixed URL and unchanged statistics/preferences. Confirm failure before code.
- [ ] Add About button and remove status-menu/error reporting actions; retain offline Privacy and retry cleanup.
- [ ] Update ID-005, dependencies, release plan, Info.plist and changelog for 1.9.0/41; preserve prior entries.
- [ ] Run hardware-free tests, fresh ARM/Intel builds, read-only checks and export/version/spec checks; review final diff.
- [ ] Obtain passing current-head CI, merge through PR, require exact-main CI before immutable publication.
- [ ] Complete signing/staging/site promotion through existing safe gates; verify live version and immutable assets. Report any actual credential/distribution blocker precisely.
