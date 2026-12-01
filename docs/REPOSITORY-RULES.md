# Main branch rules

The public repository uses two active branch rulesets for refs/heads/main.

1. **main: PRs and passing CI** has no bypass actors. It requires a PR, fresh strict app-ci from GitHub Actions, resolved review threads, and merge/squash methods. It blocks branch deletion and force pushes. These requirements apply to the maintainer too.
2. **main: maintainer code review** requires one approving review, code-owner review and dismissal of stale approvals. The sole owner, adyshev, has a PR-only exception in this review layer so maintainer-authored PRs are not blocked by GitHub's prohibition on approving one's own PR. CODEOWNERS routes every file to adyshev.

GitHub's native exception is actor-scoped, not PR-author-scoped. Project policy therefore restricts its use to maintainer-authored PRs. Outside-authored PRs must receive an explicit current-head approval from adyshev before merge. The owner can administratively change repository rules, as with any personal repository; that is not a normal merge path. Codex acts through the authorized maintainer account and has no separate privileged identity.

No exception bypasses the always-on PR/CI ruleset. Missing, pending, failed, cancelled or stale checks block merge. All protection-policy files themselves change through reviewed PRs. Private archive/site repositories retain their manual PR/CI rules where the account plan does not support native private-repository protection; do not claim those rules are enforced by GitHub.
