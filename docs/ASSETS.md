# Image provenance

These four approved assets are copied byte-for-byte from the product website’s reviewed `public/images/` assets. They were visually inspected in both appearances before reuse. The README selects native light/dark variants with `<picture>`; no recoloring, cropping or generated UI is applied.

## Settings

`window-settings-{light,dark}.png` are full-frame offscreen AppKit renders from the published v1.7.0-beta.1 app source. An isolated renderer used synthetic empty preferences, an idle updater fixture and a transport that fails if called. Only view constructors ran: no live app launch callbacks, display helpers, login-item changes, updates, reports or network requests. These are native interface renders, not desktop screenshots or a customer’s settings.

## Statistics

`window-statistics-{light,dark}.png` are full-frame offscreen AppKit renders made with `scripts/render-statistics.swift`. The 5 h 5 min totals and approximate energy values are synthetic illustrative fixtures. The About view carries Beta 1.8.0 metadata. No personal preferences, app delegate, helpers, live display session or network were used.

All four contain original project UI in English. No retired Report Issue image, personal data, desktop capture, third-party photography or AI-generated bitmap is included. Original project assets are covered by the root MIT license. The original website provenance record was reviewed before copying.

## SHA-256 checksums

| Asset | Pixels | SHA-256 |
| --- | --- | --- |
| `window-settings-dark.png` | 2160 × 2216 | `3930777a5ac99280da214aa9870b58071c398145b91ab059946d25c6c8009728` |
| `window-settings-light.png` | 2160 × 2216 | `5c85cb21c41fe10bc6c7d1845d6be1e3f3bf6ccccf42b045cf1767790f83c3d2` |
| `window-statistics-dark.png` | 2160 × 1928 | `2df60b69617f74d008a858f8b59b4a095b1285f8996888b864691a99915c6865` |
| `window-statistics-light.png` | 2160 × 1928 | `f6d4b0ade55d6073b73bd78b7668660d48881038d50b73c46026ab4e6369858f` |
