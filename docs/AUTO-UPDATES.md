# Automatic application updates

## Current architecture-specific delivery

Beta 1.8.3 connects Intel updates with the same pinned Sparkle 2.10.0 used by
Apple Silicon. Intel requires Monterey 12.0 or newer. Apple Silicon retains
macOS 26/27 and its existing `/updates/beta/appcast.xml`; Intel uses
`/updates/beta/intel/appcast.xml`. Both feeds and archives are signed with the
bundled publisher key. Feed paths, archive paths and compatibility values are
checked independently, and one atomic Pages deployment preserves both histories.

Intel builds through 1.8.2 have no updater framework. They require one manual
website upgrade; publishing a feed cannot retrofit their executable. After that,
Check for Updates and optional automatic checks/installation are available.
Saved settings, registered login paths and the recovery gate remain unchanged.
Rosetta preview builds never activate production update checks.

Native Intel old-to-new installation and live recovery deferral remain pending.
Do not confuse a working feed or synthetic gate tests with a completed physical
upgrade. The next release enables that coordinated trial.

## Physical deferral validation — 2026-10-18

Live update deferral during OFF and recovery remains **pending until the next
planned release**. The installed app and latest signed-feed item were both
Beta 1.6.13 (33), so there was no newer update to exercise. Successful physical
disconnect and explicit sleep/wake recovery, plus passing automated gate tests,
do not prove live Sparkle installation deferral. See the procedures, observations
and remaining limits in [the trial record](TRIAL-RECORD.md).

## User behavior

Use **Check for Updates…** in the menu and automatic-check/install controls in
Settings. Recommend enabling both during first-run setup, then update without
requiring approval for each routine release. Respect the user's saved choice;
update permission is separate from bug reporting. Display the current
version and concise release notes, with unobtrusive menu-bar update indication.

Check on launch and periodically using the framework scheduler, download and
verify in the background, then install at a safe opportunity. Do not force quit,
steal focus or interrupt a long-running OFF session. A pending update can wait
until normal quit or an eligible idle state. Offer **Update now** for a user who
wants to finish the display session and install immediately. If privileges or
installation location require user action, explain it rather than claiming a
silent installation succeeded.

## Integration choice

Use **Sparkle 2.10.0**, pinned by archive and complete framework hashes in `Dependencies/Sparkle.json`. It supports automatic update
checks, downloads and installation for native macOS apps. Use its existing
mechanisms rather than a custom executable-replacement script.
[Automatic updates and UI behavior](https://sparkle-project.org/documentation/custom-user-interfaces/).
Use its gentle-reminder support for a dockless menu-bar app.
[Menu-bar update reminders](https://sparkle-project.org/documentation/gentle-reminders/).

Publish immutable application archives over HTTPS. Existing beta updates use the tested ad-hoc-signed bundle; normal public downloads still require Developer ID signing and notarization. Authenticate update archives
with Sparkle EdDSA signatures, monotonically increasing build numbers and a
verified appcast. Only public verification keys belong in the client; protect
private signing keys separately from the public hosting service. Validate the
archive before installing and reject signature/publisher mismatches. The exact
Sparkle version and feed-signing options must be checked during implementation.
[Signing and appcast setup](https://sparkle-project.org/documentation/).

## Preserve the display recovery contract

The app's recovery coordinator must control every update termination/install
path, including automatic installation on quit. A relaunch callback alone is
insufficient: Sparkle documents cases where it is not invoked.
[Updater lifecycle callbacks](https://sparkle-project.org/documentation/api-reference/Protocols/SPUUpdaterDelegate.html).

- Metadata checks may run during a session; archive preparation is conservatively deferred. Automatic install/relaunch waits
  until no OFF session, restoration, live helper, warning or shortcut recording
  is active. Keep lease renewal and recovery responsive throughout.
- Before installation, cancel any pending startup OFF action. For explicit
  Update now during OFF, restore the panel and keyboard through the existing
  coordinator and wait for all old hardware writers to exit. If restoration
  cannot be confirmed, defer/cancel installation; never force-kill the helpers.
- Keep the current bundle/helpers intact until safe termination and validated
  installation. A download, verification or install failure must leave a usable
  installed app and the existing restoration paths.
- Preserve preferences, registered login path, shortcut, warning setting and
  bundle identity. Any public publisher identity migration is a separate tested
  change. Never run old and new copies together.
- Treat relaunch after update as an update launch, not a login event. Do not
  replay an OFF state or trigger opt-in login auto-off merely because the updater
  restarted the app. Leave the panel ON if hotkey or compatibility checks fail.
- Do not advertise or install a release that drops the current configuration's
  required recovery behavior. Validate supported hardware/OS locally without
  sending an installation fingerprint to the feed server. Minimum macOS alone
  is not the app's complete compatibility check.

## Publishing and beta to stable

An app PR carries its version/build. Merge and successful exact-commit CI,
signing/notarization and applicable physical validation produce the release
artifact. A bot then opens a site PR with the version, archive URL, checksum,
release notes and updater feed entry. Publish them together only after that PR
is merged and its exact commit passes CI. The updater downloads the same tested
bytes; it uses no repository credentials and does not rebuild artifacts.

Keep free beta and paid stable feeds explicitly separate. Sparkle's default
channel can be visible alongside selected channels, so a channel label alone
must not be treated as a payment boundary. A beta installation must not silently
upgrade to a paid version or become locked. Changing to paid stable requires an
explicit purchase/upgrade choice, with restoration always available.
[Channel selection semantics](https://sparkle-project.org/documentation/api-reference/Protocols/SPUUpdaterDelegate.html).

Withdraw a bad feed entry through a site PR; repair through a new, higher build
number. Do not overwrite an existing archive, move a version tag or silently
force a downgrade. Keep known-good artifacts and a tested manual recovery path.

## Privacy and validation

Disable optional system profiling and custom identifying feed parameters.
Feedback consent/IDs must not affect update requests. No account is needed for
beta updates. Audit request URLs, headers, release notes and host logs; ordinary
network metadata must be disclosed and minimized, not called anonymous. Update
checks must not be sent to GitHub Issues or treated as feedback.

Use synthetic bundles/mock sessions for automated testing: invalid signatures,
wrong publisher, incompatible release, interrupted download, offline operation,
install failure, active-session deferral, preserved settings/path and relaunch
without login auto-off. Validate a signed old-to-new upgrade on the supported
Mac in a coordinated trial; never use CI to toggle live hardware. Confirm the
actual installation lifecycle before enabling unattended installation.

## Implemented activation boundary

The menu includes Check for Updates and Settings contains independent, default-off
check/install choices. About explicitly identifies the free Beta. Missing service
configuration leaves these controls unavailable with an explanation; no placeholder
URL is requested. Existing startup/shortcut/warning preferences are unchanged.

Enable only through a reviewed configuration PR after the launch gates pass:
`SUFeedURL` must be an HTTPS `/updates/beta/appcast.xml`, `SUPublicEDKey` a
32-byte Ed25519 public key in base64 and `IDUpdateDistributionReady` true.
Never commit the private key. Each item must have `sparkle:channel` beta and a
plain custom `internalDisplayCompatibility` value `apple-silicon-portable-macos26-27-panel-v1`.
The archive must be on the same host under `/updates/beta/`, without credentials,
query or fragment. Missing/unknown compatibility or stable/default channels are
rejected. Use increasing numeric build versions. Keep optional system profiling
off and do not append identifying feed parameters. Remote release-note downloads
and version-history navigation are disabled; use reviewed inline notes.

`SURequireSignedFeed` and `SUVerifyUpdateBeforeExtraction` are enabled;
`SUSignedFeedFailureExpirationInterval=0` disables the timed unsigned-feed
fallback. The adapter also requires a successfully verified appcast item.
[Signed-feed configuration](https://sparkle-project.org/documentation/customization/).
Sparkle verifies archive signatures. Existing beta-installation updates use
Sparkle-authenticated tested bundles; website consumer downloads separately require
Developer ID signing and notarization. Future canonical GitHub beta assets may
be public. Website publication still uses its own PR and exact-commit CI. No
repository token is put in the updater. A separate feed is required for paid stable.

`UpdateGate` serializes installation on the main thread. Pending automatic
installs wait for all session/writer flags, consent, recording, settings
interaction and modal alerts to clear. Before advancing, the app cancels startup
OFF and performs a read-only target/shortcut eligibility check. New OFF actions
are blocked until the installation ends. A cancelled termination can retry;
failed updates release the gate. The on-quit path marks the next launch and the
final AppDelegate termination check still refuses unfinished restoration.
A normal user Restore and Quit may restore and finish a pending install.
Update now is the explicit option to end a session through restoration.

The one-shot launch marker suppresses login auto-off after an updater restart.
If installation is interrupted and the next launch is genuinely a login, that
one launch also conservatively stays ON. No OFF state is saved. Preferences and
the installed location are owned by the existing app/Sparkle; no custom bundle
replacement helper is added.

Before activation, exercise signed upgrades, failed signatures/publisher changes,
interrupted downloads, install failure, normal quit, cancelled quit, OFF/recovery
and preserved login paths with synthetic bundles, then a coordinated supported-Mac
trial. Unit tests alone do not establish Sparkle's complete installation lifecycle.


The adapter conservatively refuses selecting an update while a session, recovery, consent or shortcut
recording is active. Once an eligible update is selected it reserves the app:
new OFF sessions are blocked until that update cycle is dismissed, fails or
installs. This prevents a prepared external installer from overlapping a new
hardware session even if the parent subsequently crashes. It is stricter than
allowing background archive preparation during OFF. Metadata checks may still
run; no existing session is interrupted. A staged install cannot be undone merely
by disabling future automatic checks. Finish the staged update before a new OFF.

## Public source and delivery migration

The canonical source is `adyshev/internal-display`. Existing signed Apple Silicon
and Intel feeds at `updates.display.heet.me` remain active and unchanged. The
1.8.5 (40) source import is not a consumer release: it must not package, publish,
re-sign or replace those bytes, download hashes, publisher key or feed URLs.

Production signing/delivery in the new repository stays disabled until its
existing authorized credentials are safely migrated into protected main-only
`beta-signing` and `beta-staging` environments. Both
`BETA_CREDENTIALS_MIGRATED=true` and `BETA_DELIVERY_ENABLED=true` are required.
Public/fork PR CI runs on isolated standard hosted macOS runners without secrets.
No private runner or paid upgrade is required. Keep the old private repository's
signing role until the migration is completed and verified.

After activation, `Beta delivery` verifies successful publication and exact-main
CI/PR/artifact provenance, extracts the tested bundles without rebuilding, signs
both archives and feeds, and atomically publishes a Pages tree preserving both
immutable histories. It rejects altered bytes, missing architecture/history,
invalid compatibility and rollback. Website metadata promotion remains a separate
reviewed PR. The retained S3/site template is an inactive alternative.

See [connection and activation guide](SERVICE-CONNECTION.md) for environment
configuration, retry rules and the remaining native signed-upgrade trials.
Hardware-free checks do not establish physical update deferral.
