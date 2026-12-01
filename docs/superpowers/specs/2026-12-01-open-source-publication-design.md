# Open-source publication and GitHub bug reporting

## Approved intent
Replace the custom reporting system with public GitHub Issues because its constrained reports are not sufficient for investigating serious bugs. Publish app source under MIT in adyshev/internal-display. Preserve adyshev/internal-display-app privately as the historical archive. Keep the website repo private. Make the public README a polished product page using approved website images and accurate site content.

## Approaches
An issues-only public repo would keep source private; the user chose open source instead. Opening the old repo would expose private reports, Actions logs and historical metadata. A clean new repo was recommended and accepted. The new repo becomes the canonical source and public tracker; private history is never pushed there.

## Product behavior
Remove native report form, diagnostic projection, report upload and retry queue. Replace its menu/error entry with Report a bug opening only a fixed public GitHub issue-template URL in the default browser. Send no environment, diagnostics or free text in the URL. Purge obsolete saved retry payloads without changing other preferences. Keep offline app operation and restoration independent of GitHub.

Use a native GitHub issue form with app version, macOS version, Mac model/chip, external-display setup, reproduction steps, expected/actual results and recovery observations. Explain that reports and account identity are public; ask users not to paste personal data, raw logs, identifiers or personal screenshots. No report auto-submission, analytics or contact fields. Users can discuss and track their issue on GitHub, superseding the old one-way policy.

Retire the old intake: stop new acceptance and delivery before public rollout, retain only bounded private cleanup for already accepted data, then remove workers/secrets/database only after retention is satisfied. Do not publish private report content, read payloads into AI, destroy retained data early or silently keep intake active. Old clients receive unavailable reporting; their display/recovery behavior is unchanged.

## README and site
README: concise product headline, website/download and issue links, paired light/dark Settings and Statistics screenshots with documented provenance, features, requirements, installation, safety/recovery limits, source build/testing, contribution guidelines and MIT notices. No screenshot of retired report UI, unverified support claims, badges with false CI results or paid-stable/pricing discussion. Retain third-party notices.
Site: five-language GitHub and Report a bug links, native issue-template destination, public-report/GitHub-account disclosure, remove report showcase image and private intake claims, update privacy and guide copy where applicable. Keep releases/download hashes and immutable older assets unchanged until a separately approved app release. Check existing site layout in desktop/mobile themes.

## Public repository and CI
Bootstrap only a harmless README on new main; every source/change import goes through a task branch and PR. Public source has a clean initial history, noreply commit metadata, no local/private research handoffs, credentials, diagnostics, state/plans, report server or private-runner installation scripts. Preserve needed specs and build/release contracts with accurate canonical repo references.
Public fork PRs must never execute on the private self-hosted runner or receive deployment/signing credentials. Adapt validation to hosted macOS runners for the public repo with least-privilege read tokens; release/deployment gates must continue to require exact tested head/base/main commits. Do not silently bypass release provenance checks. Future versioned beta artifacts may be public in the canonical open-source repository, with the website remaining the recommended download route and all runtime hardware guards intact. Update the publisher canonical-repo/visibility guard and tests explicitly; do not merely delete provenance checks. Signing credentials remain environment secrets. Existing signed 1.8.5 feeds stay unchanged. Production signing/delivery in the new repo stays disabled until its existing-authorized credentials are safely migrated; source publication is not a consumer release. Document that remaining release-credential gate without pretending updates are broken or migrated.
Version/build remain 1.8.5/40 in the source import, with behavior in UNRELEASED. A feature release requires an explicit release decision; do not overwrite 1.8.5 artifacts or replace the installed app automatically.

## Validation and publication
Use specs before behavior changes and keep the dependency graph valid. Add meaningful regression tests for static GitHub link, absence of report uploads/retries and preservation of keyboard errors/updater URL validation. Run make test, source hygiene, fresh builds and read-only --check only; no physical trials. Site npm check, UI QA, image hashes, local and final diff review, current-head PR CI and exact-main CI are required. Publish only clean reviewed source; verify anonymous repository access and issue-template destination before site links go live. Private old reports/history remain private. Do not claim physical validation from API or software checks.

## Builder choices
Use username adyshev as copyright holder; synthetic approved images get narrow checksum-based export exceptions, not a general binary exemption. Preserve the old repo and existing public 1.8.5 download/update bytes. Do not archive the old repo until its release/signing role is migrated or explicitly documented.
