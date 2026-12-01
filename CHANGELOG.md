# Changelog

Every approved release PR adds one release entry matching the version and build in
`Resources/Info.plist`. Entries describe user-visible effects, validation and
remaining limits; previous release entries are retained unchanged.

## [1.9.0] — build 41

### Added
- Publish the app source under MIT and include the license and third-party notices in the app bundle.

### Changed
- Move Report Issue into About. It opens the same public GitHub bug form as the website in your browser; a GitHub account is required and reports are public.
- Remove the custom report dialog, diagnostic upload and retry queue. Clear only obsolete report retry data while preserving settings and local statistics.
- Keep error dialogs focused on their error message and remove the separate reporting menu entry.

### Fixed
- Discard obsolete private-report retry payloads on startup instead of retaining reports for a retired service.

### Known limitations
- Display and keyboard control, hardware guards and restoration behavior are unchanged. Hardware-free validation does not establish new physical compatibility.
- Intel remains brightness dimming on macOS Monterey 12 or newer.
- Developer ID signing and notarization remain consumer distribution gates; Sparkle signatures alone do not establish Apple notarization.

## [1.8.5] — build 40

### Added
- Hardware-free coverage for stable nonzero framebuffer identities, changed session identities and unwritten getter output.

### Changed
- Retain the framebuffer identity from the uniquely selected built-in panel and revalidate it before session power requests.

### Fixed
- Fix Turn Off being rejected on an otherwise eligible Apple Silicon Mac when the framebuffer getter returns a nonzero identity. The getter is no longer treated as a channel number that must equal zero.
- Keep Report Issue snapshots and server admission aligned with build 40 while retaining previous clients.

### Known limitations
- Physical OFF/ON, external-monitor continuity and recovery trials for this targeting correction remain pending. Passing read-only checks does not prove physical behavior.
- Intel remains brightness dimming on macOS Monterey 12 or newer; this release does not change its display-control backend.
- This beta remains ad-hoc signed and unnotarized. Signed updates authenticate release bytes but do not imply Apple notarization.

## [1.8.4] — build 39

### Added
- Documentation of the previously completed Apple Silicon 1.8.0 OFF/ON and duration-statistics trial, without extending its hardware or OS scope.

### Changed
- Use Turn Off / Turn On in both Intel and Apple Silicon menus.
- Remove the Intel preview banner from the menu. Intel still uses backlight dimming; its explanation in About and recovery controls are unchanged.

### Fixed
- Keep Report Issue snapshots aligned with version 1.8.4 build 39, with matching server admission prepared before distribution and previous clients retained.

### Known limitations
- Intel requires macOS Monterey 12 or later and dims the backlight rather than powering off the panel. Native 1.8.2 Sonoma dim/restore and keyboard restoration were user-confirmed on one Early 2015 MacBook Pro; successful Monterey operation, login behavior and Intel external-monitor continuity remain unverified.
- Both architectures retain signed beta updates. Intel builds through 1.8.2 still need one manual website upgrade; native Intel old-to-new installation and live update deferral remain to be tested.
- This beta remains ad-hoc signed and unnotarized. Update signatures authenticate releases but do not imply Apple notarization.

## [1.8.3] — build 38

### Added
- Signed Intel beta update delivery, using the same optional automatic checks and installation controls as Apple Silicon.

### Changed
- Intel now requires macOS Monterey 12.0 or newer. Apple Silicon requirements remain macOS 26/27.
- Each architecture uses its own verified update feed and archive, while preserving the existing Apple Silicon update URLs.

### Fixed
- Connect Check for Updates in Intel builds instead of showing the unconfigured-service message. Installation still waits for display and keyboard restoration and preserves settings and login registration.
- Reject updates for the other architecture and preserve both architectures' immutable update history during deployment.

### Known limitations
- Intel 1.8.2 dim/restore and keyboard restoration were user-confirmed on Sonoma on a 13-inch Early 2015 MacBook Pro. Launch at login was not tested; successful operation on Monterey is not yet confirmed.
- Intel uses brightness dimming, not panel power-off. Catalina and Big Sur are no longer supported by new builds.
- Intel versions through 1.8.2 need one manual upgrade from the website to enable future in-app updates. Live Intel old-to-new update installation remains to be tested with a subsequent release.
- This beta remains ad-hoc signed and unnotarized. Update signatures authenticate releases but do not imply Apple notarization.

## [1.8.2] — build 37

### Added
- Privacy-safe keyboard preparation reasons in the reviewed Report Issue snapshot, with recognition of older macOS major versions. Older reports remain accepted without inventing missing diagnostics.

### Changed
- Restore opt-in Launch at Login and automatic dimming after login on macOS 10.15–12 using the system login-items list. Ordinary launches and settings changes do not authorize automatic dimming.

### Fixed
- Fix Intel keyboard preparation when CoreBrightness lacks hardware-level readback, as observed on Monterey. Select a dedicated normalized-brightness backend before any change while preserving built-in targeting and session restoration.
- Replace silent keyboard preparation exits with bounded, meaningful errors instead of a generic missing-response message.

### Known limitations
- This beta remains ad-hoc signed and unnotarized. Intel uses brightness dimming, not panel power-off; automatic Intel updates remain disabled.
- Native Monterey dim/restore, external-monitor continuity, keyboard restoration and legacy login behavior require a new physical trial. The failed 1.8.1 trial and read-only capability probe do not establish successful operation.
- Automatic dimming after login still requires an active external display. Apple Silicon keeps its existing panel-control and modern login-registration paths.

## [1.8.1] — build 36

### Added
- Compile-time availability checks for the Intel application and helpers against macOS Catalina 10.15.7.

### Changed
- Intel beta now targets macOS 10.15.7 and newer, including Big Sur and Monterey, while retaining built-in-only runtime guards. This expands launch eligibility, not physically validated hardware compatibility.
- On macOS before 13, Settings explains that in-app login registration and automatic dimming after login are unavailable. Manual Login Items setup in System Preferences can launch the app without dimming; saved preferences are retained.
- Remove the unused Sparkle update framework from Intel builds so its macOS 12 minimum cannot block older systems. Apple Silicon keeps its existing updater.

### Fixed
- Resolve the macOS 13 deployment restriction that prevented the Intel beta from launching on Monterey 12.7.6.
- Guard newer login APIs and use compatible default IOKit port and fallback-icon APIs on older macOS.
- Report Issue accepts this release and retains support for previous betas.

### Known limitations
- Intel uses brightness dimming, not panel power-off. Physical Intel behavior remains unverified, including native launch, keyboard restoration and external-monitor continuity on Catalina, Big Sur and Monterey.
- Intel automatic updates remain disabled; download subsequent Intel betas from the website. Diagnostics retain the existing `unknown` OS bucket for older macOS.
- Ad-hoc signed beta, not notarized by Apple. Apple Silicon retains guarded macOS 26/27 panel power control; no new physical validation is claimed.

## [1.8.0] — build 35

### Added
- Experimental Intel MacBook beta with explicit built-in backlight dimming and guarded keyboard brightness restoration. It does not claim panel power-off or verified Intel hardware compatibility.
- Local statistics for today, this month, this year and all time, with approximate energy estimates selected automatically from built-in panel size. Statistics are never uploaded.
- Separate Intel and Apple Silicon DMGs, built and verified from the same release commit.

### Changed
- Combine About and Statistics in one read-only window, with consistent text sizes and a website link.
- Rename Restore and Quit to Quit; restoration still completes before exit.
- Center status messages in a compact translucent panel, respect Reduce Transparency, and enable messages by default while preserving explicit opt-outs.

### Fixed
- Keep Intel downloads separate from Apple Silicon; disable the ARM-only updater in the experimental Intel build.

### Known limitations
- Ad-hoc signed beta, not notarized by Apple. Intel requires macOS 13 or later at build time and runtime capability checks; no Intel model or OS combination is physically validated yet.
- Intel uses brightness-zero dimming, not panel power-off. A translated development trial on Apple Silicon preserved external output and restored keyboard brightness, but does not validate Intel hardware.
- Apple Silicon retains the existing guarded macOS 26/27 power-control route. Panels remain part of the desktop while dark.
- Energy values are approximate reference-panel estimates, not measured electricity savings. Automatic updates remain unavailable for Intel; download subsequent betas from the website.

## [1.7.0] — build 34

### Added
- Optional local display-status messages, disabled by default, with distinct recovery feedback. Messages dismiss automatically without taking keyboard focus.
- Regression coverage for repeated restoration failures, deferred updates and starting a new session after a synthetic external-display disconnect.

### Changed
- Coalesce maintenance timers to reduce unnecessary wakeups without changing guardian polling or restoration deadlines.
- Run validation, release packaging and delivery on a dedicated local macOS runner with no GitHub-hosted fallback.
- Report Issue accepts this beta while retaining support for previous releases.

### Fixed
- Show the target version's verified changelog in the update dialog, with readable headings and bullet points instead of generic update text.

### Known limitations
- This beta is ad-hoc signed and not notarized by Apple. Update archives have separate Sparkle Ed25519 verification.
- Internal panels remain part of the desktop while off; display targeting and recovery guards are unchanged.
- External-disconnect and explicit sleep/wake recovery were observed on Beta 1.6.13 with the lid open. Broader hardware coverage and live update-deferral validation remain pending.

## [1.6.13] — build 33

### Added
- Layout regression coverage for compact Settings, wrapped status text and stable window positioning.

### Changed
- Release automation now batches ordinary increments and publishes only internally approved patch, minor or major releases.
- Report Issue accepts the new beta version while retaining support for previous releases.

### Fixed
- Use the existing longer synthetic lease for a positive-path CI check, avoiding scheduling-related failures without changing production recovery timing.
- Remove the excess empty area beneath Settings controls by sizing the window to its content with consistent margins.
- Resize Settings when status text changes, without moving its top edge or clipping wrapped messages.

### Known limitations
- This beta remains ad-hoc signed and unnotarized; Sparkle updates use separately verified Ed25519 signatures.
- Physical display-off and recovery deferral trials are not part of this layout-only fix; existing safety gates remain unchanged.

## [1.6.12] — build 32

### Added
- Regression coverage for the delivery workflow’s required read permissions.

### Changed
- No application behavior changes.

### Fixed
- Give beta delivery read-only access to PR evidence so it can verify the reviewed release before signing and publishing an update.

### Known limitations
- Live update installation remains pending until the signed feed and two-version trial complete.

## [1.6.11] — build 31

### Added
- Configure the dedicated HTTPS beta feed and pinned Sparkle Ed25519 public key, exposing update controls while preserving opt-in preferences.
- Publish signed feeds and immutable archives from reviewed GitHub beta releases to separate analytics-free Cloudflare Pages hosting.

### Changed
- Separate Sparkle-signed updates for existing beta installations from Developer ID signing and notarization for public downloads.
- Retain previous update archives and reject feed rollback or replacement.

### Fixed
- Validate the release's complete immutable artifact binding before signing; the dormant preparation path previously referenced undefined provenance values.

### Known limitations
- Production activation and a two-version upgrade trial must succeed before claiming automatic updating is verified. Public downloads remain gated pending Developer ID signing and notarization.

## [1.6.10] — build 30

### Added

- Include a fixed-enum software diagnostic snapshot with every new report:
  last OFF/restore stage and outcome, helper/recovery states, shortcut registration,
  sleep assertion, launch context and updater availability.
- Preview the complete technical payload in a fixed-height, selectable,
  scrollable monospaced field before deliberate Send.

### Changed

- Remove the technical-details opt-out. Schema 2 requires the full snapshot;
  older clients and immutable pending reports remain supported.
- Require a nonblank Something Else description with the existing 500-character
  limit. Descriptions remain private intake only, excluded from GitHub and AI.

### Fixed

- Forward every allowed technical snapshot field to private GitHub issues.
- Reject incomplete snapshots and blank Other descriptions on both client and server.

### Known limitations

- Software status does not prove physical screen behavior or guarantee a diagnosis.
  No raw logs, identifying device data or automatic telemetry are collected.
- Deploy the compatible backend before distributing the updated client.

## [1.6.9] — build 29

### Added
- Regression coverage constructs the real Settings window with isolated preferences and no display services.

### Changed
- Separate Settings window construction from presentation for hardware-free validation.

### Fixed
- Attach the update status label before activating its width constraint. Previously AppKit raised an exception and Settings did not open.

### Known limitations
- Automatic update hosting and website activation are separate work. Public downloads remain gated pending Developer ID signing and notarization.

## [1.6.8] — build 28

### Added

- A polite startup notice with a single Quit action when a MacBook built-in display is unavailable.
- Hardware-free coverage for desktop/iMac rejection, missing and ambiguous panels, early termination and preservation of preferences.

### Changed

- Desktop Macs, including iMacs with built-in screens, exit before starting app services. MacBooks with no available panel receive separate reopen-lid guidance.

### Fixed

- Remove obsolete strategy references to installation counting and routine telemetry.
- Unsupported startup no longer leaves an unusable menu bar app running or starts shortcuts, update checks or login auto-off. Preferences and login registration are preserved.

### Known limitations

- Startup detection uses the same portable capability as the panel guard. Missing capability or ambiguous display enumeration fails closed. Physical desktop/lid-state trials remain pending; no power behavior is broadened.

## [1.6.7] — build 27

### Added

- Explicit startup readiness and active-login checks before automatic OFF.
- A documented reboot recovery verification matrix and user-space failure limits.

### Changed

- Automatic OFF continues through the same guarded session coordinator as manual OFF.

### Fixed

- Cancel pending login OFF before termination vetoes or error dialogs.
- Restore on system shutdown notification and block new OFF requests during shutdown.
- Do not arm automatic OFF after failed recovery-shortcut registration.

### Known limitations

- All-process SIGKILL, kernel failure and power loss cannot run application cleanup.
  Physical boot-screen behavior without the app remains unvalidated; no absolute
  reboot guarantee is claimed. Cancelled system shutdown requires app relaunch
  before another OFF session. No persistent power setting or boot daemon is added.
- Signed updates and notarized consumer distribution remain pending.

## [1.6.6] — build 26

### Added
- Activate deliberate Report Issue submission through the approved HTTPS intake.
- Add an offline privacy notice with recipients, retention and a public contact.

### Changed
- Declare optional report content and technical fields in the privacy manifest.
- Keep all report retries manual and preserve the same submission identity.

### Fixed
- Replace obsolete disconnected-report and planned-telemetry privacy language.

### Known limitations
- Signed automatic updates and notarized public downloads remain separate gates.
- Native report-only UI trials do not validate physical display behavior.
- Intake cleanup may be delayed by quotas; private issue deletion is manual.

## [1.6.4] — build 24

### Added

- Add an optional multiline problem description only for Something Else, with a
  live counter and a 500-character limit enforced in the app and report intake.
- Cover Unicode, category changes, immutable retries and private-description
  exclusion from GitHub with synthetic regression tests.

### Changed

- Keep descriptions in the private intake for human review within the existing
  seven-day expiry window, including after structured GitHub issue delivery.
- Raise bounded report envelopes to 8 KiB for escaped Unicode; retain old payload
  compatibility and existing privacy restrictions on GitHub, AI and logs.

### Fixed

- Fit the Report Issue window to visible content, removing excess bottom space and resizing for optional descriptions, technical details and delivery messages.
- Exclude hidden descriptions when changing categories and preserve the original
  description on retries instead of sending edited answers under the same key.

### Known limitations

- Deploy compatible intake validation and update collection disclosures before
  enabling this client. No deployment, app installation or live report is included.
- Free text may contain personal information; it is not anonymized. Scheduled
  cleanup and provider storage retention retain their existing limitations.

## [1.6.3] — build 23

### Added

- Cover redirect responses for GitHub token and issue requests without following
  another URL or forwarding credentials.

### Changed

- Retain earlier beta report versions in the release catalog.

### Fixed

- Use manual redirect handling supported by Workers. The previous redirect mode
  failed before GitHub token requests could be sent in the deployed runtime.
- Preserve safe token retries and quarantine uncertain issue responses.

### Known limitations

- Live delivery verification is pending this fix's approved deployment; public
  intake and the native report endpoint remain disabled.

## [1.6.2] — build 22

### Added

- Add a single aggregate delivery-health row using fixed error categories to
  diagnose safely retried GitHub delivery failures without raw logs or user data.

### Changed

- Preserve existing report versions while adding the new beta release catalog.

### Fixed

- Make credential, signing, transport and definite HTTP failures distinguishable
  for operators while preserving one-hour backoff and ambiguous-write quarantine.

### Known limitations

- Live delivery troubleshooting is ongoing; intake remains suspended until the
  end-to-end test succeeds. Native report endpoint activation is still pending.

## [1.6.1] — build 21

### Added

- Prepare Cloudflare Workers Free + D1 Report Issue delivery with separate public
  intake/private delivery, atomic admission, retry recognition and expiry cleanup.
- Add Terraform for D1 schema, Workers, route controls and scheduling, with
  deployment, collection and delivery disabled by default and secrets outside state.
- Test real SQLite triggers, bounded JSON parsing, private-data rejection,
  response-loss recovery, protocol parity and synthetic GitHub App signatures.

### Changed

- Select Cloudflare Free for reporting; retain AWS only as an inactive reference.
- Accept the new beta report release while retaining the previous release catalog.
- Validate pinned Cloudflare Terraform and Node-based Workers tests in PR CI.

### Fixed

- Reject ambiguous duplicate JSON keys and unavailable storage without falsely
  acknowledging acceptance in the new Cloudflare intake.

### Known limitations

- No infrastructure or endpoint is deployed; credential use and deployment need
  separate approval. Production Workers/D1 behavior and Free CPU compliance are
  unvalidated. Quota exhaustion can interrupt reports and postpone cleanup.
- Display controls, compatibility guards and installed application remain unchanged.

## [1.6.0] — build 20

### Added

- Align the updater compatibility contract with macOS 26/27 portable eligibility;
  keep pending reports from 1.5.6 readable while tagging new reports as 1.6.0.

- Clearly label the version as Beta in the About window.
- Capability-based eligibility for Apple Silicon MacBooks on macOS 26.x and 27.x,
  with synthetic registry tests covering different chip suffixes and panel sizes.

### Changed

- Replace exact Mac model, OS patch, registry address and resolution allowlists
  with portable-hardware, internal-controller and dynamic geometry checks.
- Set the bundle and all executable deployment targets to macOS 26.0.

### Fixed

- Reject duplicate internal candidates even when one matches a requested session
  identity. Recheck framebuffer channel and geometry before every power request.
- Reject ambiguous or full display enumeration instead of selecting its first
  built-in result.

### Known limitations

- Unknown driver layouts and OS majors outside 26/27 remain unsupported.
  Physical testing across additional models and OS versions is pending; this
  revision has not changed power APIs or the recovery/keyboard protocol.
- Builds remain ad-hoc signed and not notarized; website distribution readiness
  is separate from release creation.

## [1.5.6] — build 19

### Added

- Add an original high-resolution macOS application icon for Finder, System
  Settings/login items and About, with vector-rendered standard/Retina sizes.
- Prepare an AWS serverless Report Issue adapter with atomic DynamoDB admission,
  idempotency, scheduled Lambda delivery and explicit expired-record cleanup.
- Add Terraform for the report service and protected state backend, disabled
  activation defaults, least-privilege roles, operational alarms and budget.
- Lock Lambda dependencies and validate the actual Linux package and Terraform
  in credential-free CI. No AWS resources or live service are created by this PR.

- Bundle pinned Sparkle 2.10.0 with archive and framework integrity verification,
  Check for Updates, independent update preferences and gentle update indication.
- Gate update installation on session/recovery/helper/interaction state, preserve
  the login path and preferences, and suppress login auto-off on updater relaunch.
- Add a native structured Report Issue form, removable technical details,
  immutable manual retries across restart and an asynchronous HTTPS transport.
- Add a provider-neutral durable report intake and server-only GitHub App worker
  with strict field catalogs, admission limits and ambiguous-delivery quarantine.

- Add release-triggered signing/notarization, private immutable staging, site PR CI
  gates and ordered signed-feed promotion. Hosting, credentials and activation
  remain unconfigured.

### Changed

- Report Issue requires a deliberate problem choice and previews optional coarse
  macOS/display context; no model, serial, display names or raw errors are collected.
- About identifies Internal Display as a free Beta explicitly.
- Packaging admits only the complete pinned Sparkle tree and its reviewed links.
- Specifications document service activation, privacy and signed-upgrade gates.

### Fixed

- Keep update-triggered termination from bypassing unfinished restoration even
  when Sparkle does not call the relaunch callback.

### Known limitations

- Production update feed, Developer ID signing/notarization, report hosting and
  GitHub App credentials are not configured. The default build does not check for
  updates or send reports; its UI states that these services are not connected.
- The updater needs a coordinated signed old-to-new lifecycle trial before
  unattended installation is enabled. Automated tests do not prove physical OFF/ON.
- Manual reports have no free text, contacts, attachments or correspondence.
  Service activation also requires finalized privacy disclosures and manifest.

## [1.5.5] — build 18

### Added

- Publish verified beta prereleases after each merged PR passes exact-commit CI,
  with beta-labelled tags, DMG filenames and release notes.
- Record website requirements for specification-driven development and automatic
  deployment after PR merge and successful CI on the exact main commit.

### Changed

- Separate release creation from distribution readiness. Keep GitHub releases
  private and use only the product website for end-user beta downloads until paid
  stable; consider Mac App Store distribution separately afterward.
- Stage all four assets in a draft, verify their hashes and sizes, then publish
  the beta. Matching completed releases are accepted as read-only retries.

### Fixed

- Remove the draft-only publication restriction that hid completed builds from
  the repository's published releases, while retaining CI and integrity gates.

### Known limitations

- Builds remain ad-hoc signed and not notarized. Website launch, signing,
  feedback and automatic updates remain separate pending work.
- Display and keyboard behavior and strict hardware compatibility are unchanged;
  this release adds no new physical validation or compatibility claims.

## [1.5.4] — build 17

### Added

- Prepare the first sanitized source import into the private application
  repository, with source-export checks that reject known local diagnostic and
  personal-path patterns before upload.
- Add hardware-free macOS CI, fresh application builds and signature/image
  verification. The workflow never sends a live panel or keyboard power command.
- Add versioned specification documents, an explicit dependency index and an
  impact query that links requirements to source files and regression tests.
- Add a mandatory structured changelog and release-note extraction tied to the
  exact application version and build.
- Prepare DMG packaging and a private draft GitHub release after a merged commit
  passes CI. The workflow becomes available when this PR is merged; this entry
  does not claim that a release has already been published.

### Changed

- Require every application PR, including documentation-only changes, to increase
  the version and build, preserve previous changelog entries and review affected
  specifications before merge.
- Keep consumer distribution gated on Developer ID signing, notarization and
  website readiness. Draft ad-hoc builds are development artifacts and do not
  become public beta downloads automatically.

### Fixed

- Make test-only helper timing tolerant of slower CI scheduling while retaining
  bounded failure checks. Production helper timing and display behavior remain
  unchanged from version 1.5.3.

### Known limitations

- Support remains restricted to Mac16,13 on macOS 27.0.1 with the validated
  2880×1864 built-in panel and exact framebuffer identity. Other configurations
  fail closed; this release does not broaden hardware compatibility.
- The dark internal panel remains part of the desktop, so windows and the pointer
  may enter its area. The app does not override lid sleep or provide a lock screen.
- Hardware behavior is unchanged. Automated CI and API return codes cannot prove
  physical display behavior; relevant future changes require coordinated trials.
- Privacy-safe reports, automatic updates, public website downloads and a
  consumer-signed/notarized release are planned but are not implemented by this
  import. No telemetry or diagnostic upload is enabled.
