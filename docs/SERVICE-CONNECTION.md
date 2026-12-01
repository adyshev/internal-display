# Connecting signed beta updates

The canonical source is public at `adyshev/internal-display`. The existing
signed Apple Silicon and Intel feeds remain at `updates.display.heet.me` on
Cloudflare Pages Free. Source publication preserves their URLs, publisher key,
immutable 1.8.5 archives and website download bytes. It creates no consumer
release and does not replace an installed app.

## Credential migration gate

Production delivery in the new public repository remains disabled. No production
signing or deployment credential is copied into source, PR CI or logs. The old
private `adyshev/internal-display-app` repository retains its historical signing
role until migration is completed and verified; do not archive it prematurely.

Before activation:

1. Review the canonical main workflow and configure `beta-signing` and
   `beta-staging` environments restricted to main. Public/fork PR validation
   stays on isolated standard GitHub-hosted runners without secrets. Do not
   register private runners for public source.
2. Safely migrate the existing authorized Sparkle signing seed into the
   `SPARKLE_PRIVATE_KEY` environment secret; verify it matches the bundled public
   key. Keep current feeds and installed-client trust unchanged. For notarized
   distribution, separately configure `DEVELOPER_ID_P12`, `DEVELOPER_ID_PASSWORD`,
   `NOTARY_PRIVATE_KEY`, `NOTARY_KEY_ID`, `NOTARY_ISSUER_ID` and
   `DEVELOPER_ID_IDENTITY`. Developer ID signing and notarization remain required
   for website consumer downloads.
3. Configure staging environment secret `CLOUDFLARE_PAGES_API_TOKEN` with only
   the required Pages deployment permission, and variables
   `CLOUDFLARE_ACCOUNT_ID` and `UPDATE_PAGES_PROJECT`. Keep secrets out of output.
   Preserve the existing project and both complete archive histories.
4. Choose the explicit `BETA_SIGNING_MODE`: `sparkle-beta` authenticates existing
   beta-installation updates; `notarized` additionally Developer ID signs,
   notarizes/staples and verifies Gatekeeper. Sparkle signing alone does not
   establish consumer distribution readiness.
5. Only after safe migration set `BETA_CREDENTIALS_MIGRATED=true` and
   `BETA_DELIVERY_ENABLED=true`. Both are required in the canonical repository.
   Source publication leaves them unset. Use a separately approved higher-version
   release, never imported 1.8.5, for the next delivery and coordinated update trial.

No paid plan or runner upgrade is part of this migration. Standard public
GitHub-hosted runners and the existing Free hosting remain the selected path.

## Release flow and retries

`Beta delivery` listens for completed App CI main runs because releases made by
GITHUB_TOKEN do not trigger another release workflow. It proceeds only when the
publication job succeeded; a manual retry takes an explicit published beta tag.
Neither path bypasses immutable release, main ancestry, reviewed PR/head/base,
exact-main CI, artifact or hash checks.

Preparation downloads the tested dual-architecture DMGs, verifies their complete
release manifests and bundle metadata, and signs the matching extracted bundles
without rebuilding. It signs and verifies each archive and appcast using the
bundled publisher key. The staging job validates prior feeds/catalogs, preserves
both immutable histories and deploys one atomic Pages tree. Partial history,
changed bytes, decreasing builds, cross-architecture metadata or hosting failures
block promotion. Existing feeds are never overwritten with different same-version
bytes. The Pages 25 MiB per-file limit is enforced before promotion.

Retry a failed staging job using the original retained signed artifact; signing
again may change bytes. An expired source artifact or immutable collision needs
release engineering reconciliation, never bypassing provenance or replacing a
version. Feed withdrawals and code fixes use reviewed PRs and passing CI; fixes
get a higher build. Website download metadata remains a separate site PR and
exact-main deployment gate. The retained S3/site promotion scripts are an inactive
alternative, not the configured Pages delivery path.

## Local safety and remaining validation

Installed apps use the existing signed feeds without repository credentials.
Settings and registered login paths remain intact. Sparkle install/relaunch waits
for OFF/recovery, helpers and user interactions to finish; never terminate
restoring helpers. An update relaunch does not trigger login auto-off. Network
failure leaves local recovery functional.

Credential migration and coordinated native old-to-new update/deferral trials
remain pending. Hardware-free policy tests, builds and read-only checks cannot
establish physical behavior or a completed live installation. Do not trigger live
power transitions in CI. Follow [automatic updates](AUTO-UPDATES.md),
[release policy](RELEASE-PIPELINE.md) and [trial scope](TRIAL-RECORD.md).

Bug reports now use public GitHub Issues; the retired private report service and
its credentials are not part of update activation or this source export.
