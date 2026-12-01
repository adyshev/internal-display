# Public GitHub bug reports

Report a bug opens the native GitHub issue form at https://github.com/adyshev/internal-display/issues/new?template=bug_report.yml . The app and site use this fixed destination; they do not upload diagnostics, put environment data into URL parameters or submit issues automatically.

Reporting requires a GitHub account. Issues, account identity and comments are public. The form asks for app/macOS version, product model/chip, display setup, reproduction, expected/actual results and recovery observations. Users choose what to submit. Do not post personal information, raw logs, personal paths, serials, device identifiers or private screenshots. GitHub discussions can clarify reproduction; no individual response or fix is guaranteed.

The custom native form, typed diagnostic snapshot, HTTPS intake and persistent retry queue are retired in this source. Existing 1.8.5 clients retain their historical UI until updated; the old private service may be unavailable. Old private issues and descriptions remain private and are never copied into public issues or AI inputs.

Service retirement is operated from the private archive: disable intake and GitHub delivery, retain only bounded expiry cleanup for accepted data, and preserve the prior privacy retention commitment. Public source contains no report server, database, deployment credentials or legacy user records. No account or network access is required to use the app or recover the display.
