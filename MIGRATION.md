# Source and installation migration

The public repository starts from a reviewed source snapshot. It does not contain prior private Git history, reports, CI logs, local diagnostics, credentials, Terraform state or installed builds.

Source publication does not install or relocate the app. Preserve `local.dotfiles.InternalDisplay`, preferences and the registered login-item bundle path when replacing an installation. Use the app's restoration coordinator before quit, wait for all restoring helpers, and never run competing copies. A failed or unconfirmed restoration blocks replacement.

The source removes legacy manual report upload/retry storage. Startup clears only the former report retry key; unrelated preferences and session recovery remain unchanged. The fixed GitHub link sends no diagnostics. Existing 1.8.5 binaries remain unchanged; new source behavior ships only in a separately approved release.

Existing download/update bytes stay immutable. Signing credentials and feed ownership require explicit secure migration before a new repository can deliver a consumer update; source CI alone does not establish signed delivery. See docs/SERVICE-CONNECTION.md.
