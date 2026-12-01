# About bug reporting release

The user requests a new release with Report Issue moved into About and opening the same GitHub bug form as the website. Use the existing native About links row and fixed browser URL; no embedded web view, diagnostic collection, upload or automatic issue submission. Remove reporting from the status menu and error alerts. Preserve settings, legacy retry cleanup, power guards and recovery.

Release this feature batch as 1.9.0 build 41 through a reviewed release PR, current-head CI, exact-main CI and immutable beta assets. Carry the pending MIT bundle notices and public CI portability fixes. Existing versions and feed trust must remain intact. Consumer delivery still requires the configured signing/distribution gates; never describe Sparkle signing as notarization.
