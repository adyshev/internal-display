# Distribution and source publication

The approved free beta is distributed from https://display.heet.me with separate Apple Silicon and Intel downloads, pinned SHA-256 values and visible ad-hoc/unnotarized disclosures. Installation guidance uses per-app macOS approval; never recommend disabling Gatekeeper or removing quarantine globally.

The canonical public source and bug tracker are https://github.com/adyshev/internal-display under MIT. Future versioned beta artifacts may be public GitHub release storage after exact-commit CI; the website remains the recommended end-user installation route. Publishing source is not a new binary release. Existing 1.8.5/40 downloads and signed feeds remain immutable.

## Compatibility and safety

Apple Silicon portable macOS 26/27 uses guarded built-in panel power; Intel Monterey12+ explicitly dims the built-in backlight. Eligibility is not physical validation of every Mac. Never bypass runtime guards, silently substitute a different backend, override lid/manual sleep, or make recovery depend on networking/payment. See README.md and docs/TRIAL-RECORD.md.

Developer ID signing and notarization remain requirements for a notarized consumer channel; current beta status is stated explicitly. No false Apple endorsement, clean-Mac compatibility claim or guaranteed physical recovery is implied by signatures, source review or CI.

## Clean public source

Only reviewed current source, tests, specs, license notices and four documented synthetic README images are imported. Prior private Git history, reports, Actions logs, diagnostic research, machine-specific handoffs, local builds, credentials and infrastructure state are excluded. Commit metadata uses GitHub noreply identity. Run the narrow source-export check and manual review before push.

Retain Dependencies/Sparkle-LICENSE.txt. The historical panel API research reference TCXM/clamless is MIT-licensed; see THIRD-PARTY-NOTICES.md. This does not replace required dependency notices or imply ownership of third-party code.

## Release migration

Public PR CI uses isolated hosted macOS runners. Do not attach the private self-hosted runner to the public repo. Signing/delivery secrets belong only to reviewed main release environments. The new source import does not activate an unconfigured production signing workflow. See docs/RELEASE-PIPELINE.md and docs/SERVICE-CONNECTION.md for gates before the next release.
