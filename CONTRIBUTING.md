# Contributing

Start with a focused issue or pull request in [adyshev/internal-display](https://github.com/adyshev/internal-display). Bug reports and account identities are public. Include only the technical details requested by the issue form; never post personal information, raw logs, personal paths, unique identifiers or private screenshots. Do not send user-submitted reports to AI tools.

## Before changing behavior

Read [the development process](docs/SPEC-DRIVEN-DEVELOPMENT.md), the relevant specification in `specs/`, and [dependencies](docs/DEPENDENCIES.md). Record behavior, acceptance criteria and dependencies before implementation. Keep `specs/index.json` and code/validation links current. Proposed behavior must not be marked implemented or physically validated.

Only the built-in display and keyboard may be targeted. Keep strict hardware guards and session-scoped changes. Preserve restoration on quit, sleep, external disconnect and parent/helper failure. Startup features stay opt-in. Apple Silicon panel power off and Intel brightness dimming must remain explicitly distinguished. Never add global display sleep, persistent display configuration, lid-sleep overrides or firmware/thermal changes.

## Validate safely

Run `make test`, build into a fresh output directory, and run the resulting executable with read-only `--check` (or `--check --allow-no-external`). See [README.md](README.md#build-from-source). Do not run live power/display transitions as automated validation or execute diagnostic experiments as routine checks. Coordinate physical trials with a human observer after relevant changes. API return codes do not prove physical behavior.

Preserve existing preferences and the registered login-item bundle location. Never run two copies or kill restoring helpers to speed up a test. Include relevant test results and any physical-validation limits in the PR.

## Submit a pull request

Use a task branch such as `codex/short-description` and open a PR targeting `main`. Review the final diff and run `python3 scripts/check-source-export.py` before pushing. This narrow hygiene check complements manual review; it is not a complete personal-data scanner. Keep diagnostics, desktop captures, private reports and local paths out of the repository and PR.

Ordinary PRs retain the version/build and add notes to [UNRELEASED.md](UNRELEASED.md). Release changes follow [the release policy](docs/RELEASE-PIPELINE.md). Merge through GitHub only after every applicable check passes for the current head; changed heads or bases require fresh validation. A release also requires CI on its exact merged commit. No direct pushes to `main`.

Contributions are provided under the repository’s [MIT license](LICENSE). Preserve third-party licenses and document asset provenance in [docs/ASSETS.md](docs/ASSETS.md).

## Main branch protection

Changes reach main only through a PR with a successful, up-to-date app-ci check. Outside contributions require approval from the code owner, @adyshev; new pushes invalidate stale approval. Maintainer-authored PRs may use the maintainer’s review-only exception after independent review, while PR and CI requirements still apply. Force pushes and deletion of main are blocked.
