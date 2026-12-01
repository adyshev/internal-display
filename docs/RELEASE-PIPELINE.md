# Repository and release policy

`adyshev/internal-display` is the canonical public source and bug tracker.
`adyshev/internal-display-app` stays private as historical release/signing storage;
its history and reports are never imported. `adyshev/internal-display-site` stays
private. The website is the recommended download route. Future verified beta
assets may be public in the canonical repository.

## Source publication

The only direct-main bootstrap was the reviewed README-only commit
`cb5e4ea39a42b0b93fca531e9d5361439b4e73dd`. Version policy pins its exact tree
and README bytes. The source import retains version 1.8.5 (40), is an ordinary
increment, and produces no DMG, tag, release or feed update. Existing signed
1.8.5 bytes, download hashes and feed histories remain unchanged. Do not package,
re-sign or republish the imported version. New functionality remains in
UNRELEASED.md until an explicit feature-release decision.

Every subsequent change uses a task branch and PR targeting main, including
docs, images, version/build and release metadata. Never push directly to main,
force-push/delete it, or merge locally and push the result. Review the final diff
and all applicable checks for the current head and base; missing, pending,
failed, cancelled or stale results block merging. Revalidate after a head/base
change and merge only through GitHub. Require CI on the exact merged commit
before publication or deployment. These gates apply even without branch
protection; do not claim GitHub enforces a gate unless configured and verified.

## Isolated public validation

Public and fork PRs use standard GitHub-hosted `macos-26-intel` runners with a read-only
contents token and checkout credential persistence disabled. There is no private
self-hosted runner, signing/deployment secret, `pull_request_target` execution,
local runner installation or paid runner upgrade. The report backend and its
Terraform/Lambda smoke jobs are retired from this source tree.

App CI checks the exact head and base ancestry, version policy, source hygiene,
specifications/dependency graph, immutable changelog and whitespace. It verifies
the pinned updater dependency, runs `make test` with `CI_HARDWARE_FREE=1`, and
builds fresh Apple Silicon and Intel bundles. It never launches real app UI,
prepares hardware or performs display/keyboard transitions. Fake clients and
processes establish software behavior only; physical trials require a user.
Main runs are not cancelled by later commits.

## Explicit release PRs

Ordinary PRs keep version/build unchanged and accumulate UNRELEASED.md notes.
Fork contributions use this ordinary path; prepare the release PR on a canonical
repository task branch so retained release artifacts satisfy the repository-owner
provenance guard. An internally approved release PR updates release-plan.json with type, version
and build, increases both bundle numbers, and prepends the corresponding
CHANGELOG.md entry. Patch releases fix the current release; feature batches
require a minor/major release. Preserve previous notes. A single semantic
increment and matching release plan are mandatory; an old retained plan does
not release an ordinary merge.

Release PR CI builds and packages both architecture bundles once. Each DMG is
verified without launching the app and has checksum, source-bound release
manifest and changelog-derived notes. Intel files have the `-Intel` suffix.
The exact verified files are retained as immutable Actions artifacts for 30 days,
bound to head, base, run, attempt and PR number. Artifacts in the public repository
must contain only reviewed release files, never diagnostics or credentials.

Only a release-changing push to canonical main after successful app-ci may run
the publisher with contents-write access. The publisher requires:

- The exact public `adyshev/internal-display` repository and main branch.
- The publishing run/job's exact commit, workflow and latest applicable success.
- Artifact ID, digest, ownership, lifetime, name and creation time bound to CI.
- The merged PR, final reviewed head and base, pre-merge current-head CI and its
  retained artifact, expected merge parents and current main ancestry.
- Complete verified bytes, committed notes and an unused immutable version.

The publisher stages `v<version>-beta.1` as a draft, verifies both complete asset
sets, then publishes with `prerelease=true` and `make_latest=false`. Drafts are
only temporary upload stages. Public beta storage does not establish Developer
ID signing, notarization or physical validation. Website consumer distribution
retains those separate readiness gates.

## Retry and immutability

Retry failed publication with its original successful artifact. A draft pins its
original run/attempt, artifact ID/digest, commit and asset hashes; rebuilt bytes
cannot fill it. Same-commit mutations are serialized. Existing assets are never
overwritten or deleted. Published retries are read-only and require exact notes,
assets and tag; missing or conflicting published files fail closed. Expired
artifacts require release engineering reconciliation, never a provenance bypass.
A workflow-changing target may require a narrowly authorized credential if GitHub
refuses its release token; do not weaken the merge/CI gates.

## Signed update delivery

See [AUTO-UPDATES.md](AUTO-UPDATES.md) and
[SERVICE-CONNECTION.md](SERVICE-CONNECTION.md). Existing signed feeds remain
active at their existing URLs. Production signing/delivery in the new public
repository is disabled until credentials are safely migrated into protected
main-only environments. Both `BETA_CREDENTIALS_MIGRATED` and
`BETA_DELIVERY_ENABLED` must explicitly be true. No production secret is part of
the source import or public PR CI. Preserve the old private repository's signing
role until the transition is completed and verified.

After activation, delivery verifies the published release and exact-main/PR
provenance, signs the tested bundles without rebuilding, preserves immutable
archives and promotes both feeds atomically. Website download metadata changes
remain a separate site PR with current-head and exact-main CI. Rollbacks also
use PRs: withdraw a feed item or release a fix with a higher build. Never move a
tag, overwrite a version, silently downgrade, replace the installed app during
source publication or bypass recovery guards.

## Export hygiene

Review the final source and clean public history. Run
`python3 scripts/check-source-export.py` before push; its narrow checks complement
manual review. No personal paths, diagnostics, report payloads, local handoffs,
credentials or private historical commits belong in public artifacts, issues,
PRs or CI logs. Use a public noreply commit identity. Recovery must remain local
and independent of GitHub, network access or payment.
