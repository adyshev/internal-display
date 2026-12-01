# Specification-driven development

The repository uses short, versioned specifications as the agreed contract for
behavior. They live beside the code, go through the same PR review and link to
implementation, tests and prerequisites. No external service or new account is
required. `specs/index.json` is the explicit dependency map; it is not an
inferred graph or a replacement for a package lockfile.

## Working sequence

1. Identify affected specs with `python3 scripts/check-specs.py --impact PATH`.
   Review the returned direct and transitive dependants; the map reflects declared
   relationships only and cannot discover omitted dependencies automatically.
2. For a new behavior, copy `specs/TEMPLATE.md`, allocate an unused `ID-NNN` and
   register it as `proposed`. For a change, update its existing contract first.
   Explain observable outcomes, recovery/privacy constraints and exclusions.
3. Add or update the implementation and meaningful hardware-free regression
   checks. Reference existing files in the index. Run the spec checker, normal
   tests and a fresh build; use only read-only hardware eligibility checks.
4. Record evidence honestly. `proposed` means not implemented; `implemented`
   means source and test coverage exist; `validated` additionally requires
   recorded evidence for the stated scope. Status never establishes compatibility
   with untested machines or proves physical behavior from API success.
5. Ordinary PRs retain version/build and collect notes in `UNRELEASED.md`.
   For an internally agreed release, declare type/version/build in `release-plan.json`
   and increase both application version and build. Add
   exactly one new top entry to `CHANGELOG.md` using `## [1.2.3] — build 4` and
   the Added, Changed, Fixed and Known limitations sections. Describe what changed
   and why; do not replace notes with commit lists or empty generated summaries.
6. Review the final diff and all affected contracts. Obtain passing CI on the
   current head/base, merge only through the GitHub PR, then require CI on the
   exact merged release commit before the DMG is verified and the beta prerelease is published.

Implementation work may update specs and code together within a PR, but changes
must not silently contradict the reviewed contract. Documentation-only changes do not require a release or version bump.
Minor/major releases batch functional increments; patch releases contain fixes
to the current release. A proposed prerequisite must not be presented as already available.

## Local commands

```sh
python3 scripts/check-specs.py
python3 scripts/check-specs.py --impact Sources/PanelPower.c
python3 scripts/check-specs.py --base FULL_TESTED_BASE_SHA
python3 scripts/release-notes.py --output build/release-notes.md
```

Use the exact full base commit for the history check; placeholders in this example
are explanatory, not valid arguments. Create the output directory before extracting
notes. The checker rejects unknown spec IDs, cycles, duplicate records, missing or
escaping file references, incomplete documents, stale release notes and modified
prior changelog entries. It does not certify that prose is correct, that a test
asserts every criterion, or that a dependency list is complete; review remains
mandatory. The approved README-only initial commit has one narrow bootstrap
exception because it predates both metadata and changelog.

## Baseline and boundaries

The first specs describe existing guarded panel control, session recovery,
keyboard coordination and recovery consent separately from proposed reporting
and updating. They do not assert that the free public beta is ready. Physical
observations are limited to the checked-in trial record. DMG automation stages assets and then publishes beta prereleases in the private
repository. Signing, notarization and website launch are separate readiness
work; they do not block versioned GitHub beta releases. The website repository
also uses SDD and deploys automatically only after merge and successful CI on
the exact main commit. See [release policy](RELEASE-PIPELINE.md),
[dependency register](DEPENDENCIES.md) and [distribution readiness](DISTRIBUTION.md).

Specifications and change summaries must not contain personal paths, raw local
logs, screenshots of a desktop, user content, identifiers or conversation metadata.
Record reproducible, sanitized evidence rather than copying private diagnostics.
