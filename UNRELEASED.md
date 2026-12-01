# Unreleased changes

- Protect main with mandatory PRs/fresh app-ci, blocked force pushes/deletion and maintainer code-owner approval for outside contributions.

- Use the standard isolated hosted Intel macOS runner for public CI while still building both target architectures; make test fixtures explicit about platform behavior.
- Include the MIT license and third-party notices in future app bundles and verify them during packaging.
- Publish application source under MIT with a product README, reviewed interface images and public GitHub bug form.
- Replace the native custom reporting form/upload/retry queue with a fixed browser link; clear only obsolete report retry storage and preserve local error messaging, settings and recovery.
- Move public contributor validation to isolated hosted macOS CI; preserve exact-commit release gates and existing 1.8.5 update/download bytes.

These source changes are not included in the existing 1.8.5 (40) download. Production signing configuration in the new repository remains a gate before its next consumer release.
