# Dependency map

The machine-readable graph is specs/index.json. Update specs, code and validation together; scripts/check-specs.py checks references and cycles.

- ID-001/002/003: AppKit, CoreGraphics, Carbon, IOKit and private IOMobileFramebuffer/CoreBrightness APIs provide guarded built-in-only control. Keep session registry/framebuffer identity, geometry, helper leases and restoration boundaries; OS/API availability does not prove physical behavior.
- ID-004: opt-in login registration and recovery shortcuts use version-aware ServiceManagement/CoreServices behavior. Preserve preferences and stable bundle paths.
- ID-005: About’s Report Issue button opens the fixed public GitHub bug form; no diagnostic transport, report server, external runtime package or retry queue remains. Keyboard-preparation status and updater URL validation remain local modules.
- ID-006: Sparkle 2.10.0 is pinned by Dependencies/Sparkle.json with complete archive/framework verification. Keep the upstream license, signed feeds, release ordering and OFF/recovery update deferral. Existing deployed feeds are separate from new-repo signing configuration.
- ID-007: GitHub PR checks, isolated hosted macOS runners, immutable Actions artifacts and release API provide source/artifact provenance. Exact tested head/base/main checks remain mandatory. Private runner installation and report infrastructure are omitted from public source.
- ID-008: the private website repository owns the Astro product site, downloads and website-only statistics. Public app source adds no website analytics or services.
- ID-009/010: local-only statistics and explicitly labelled Intel dimming retain their existing hardware/OS limits.
- ID-011: MIT, reviewed notices, four checksum-pinned synthetic website images and a static GitHub issue template support public documentation. Images have provenance in docs/ASSETS.md; no personal screenshots or raw diagnostics are accepted by the source-export gate.

Build/validation tools are Apple Swift/C tools, Python3 standard library and Node24 for synthetic tests. No third-party Python runtime dependency is needed by the application. No new cloud resource, paid plan, AI processing or automatic diagnostic sharing is introduced.
