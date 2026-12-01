# Panel and keyboard compatibility evidence

Research reviewed 2026-10-20. A vendor's target requirement is not a physical
validation matrix. Current implementation already has no MacBook model or panel
resolution allowlist; eligibility requires Apple Silicon, macOS 26/27 and a
uniquely identified built-in framebuffer. Those guards remain unchanged.

| Source | What it establishes | What it does not establish |
| --- | --- | --- |
| [Clamless](https://github.com/TCXM/clamless#how-it-works) | Uses IOMobileFramebufferRequestPowerChange and targets Apple Silicon MacBooks on macOS 13+. | Its combined SkyLight topology/power path does not validate our panel-only path or external-monitor behavior on every model/OS. |
| [Lunar FAQ](https://lunar.fyi/faq) | Documents Apple Silicon disconnect from macOS 13; Intel uses brightness/gamma/mirroring. | Not evidence of our power-only API on Intel or older macOS. |
| [Keyboard backlight implementation](https://github.com/noluyorAbi/macos-keyboard-backlight) | Documents KeyboardBrightnessClient on Apple Silicon/Intel with backlit keyboards. | Does not prove our exact suppression/restoration protocol or panel compatibility. |
| [TwinKley](https://github.com/emrikol/TwinKley) | Uses CoreBrightness; labels Intel compatibility unknown. | No complete model/OS matrix. |

No complete, verified model-by-model matrix for the exact panel-only and keyboard
session protocol was found. macOS 13/14/15 on Apple Silicon are research
candidates, not newly supported releases. Intel needs a different panel backend;
brightness-zero is not an acceptable substitute. Do not infer support for a new
chip/model merely from architecture or symbol availability.

Before broadening eligibility: build and dependency availability review for the
candidate OS, read-only identity check, then coordinated OFF/ON trials observing
both panels and the keyboard; mouse/keyboard input, sleep/wake, quit, helper
failure, no-external recovery and reconnect. Keep trial evidence separated from
API acknowledgements. No live power trials are part of automated validation.

## Energy
[Apple's M4 14-inch environmental report](https://images.apple.com/environment/pdf/products/notebooks/MacBook_Pro_14-inch_PER_Oct2024.pdf)
and [16-inch January 2023 report](https://images.apple.com/my/environment/pdf/products/notebooks/16-inch_MacBook_Pro_PER_Jan2023.pdf)
report whole-system idle/display-on, sleep and off consumption, not the isolated
panel's power saved by this app. Neither charger ratings nor idle-minus-sleep
are valid panel estimates. No consistent panel-specific measurements for every
eligible model/brightness/HDR state were found. Statistics therefore show time
only, without estimated kWh, cost or environmental claims.

## Additional exact-symbol evidence
- [macOS 11.3 SDK stub](https://github.com/phracker/MacOSX-SDKs/blob/041600eda65c6a668f66cb7d56b7d1da3e8bcc93/MacOSX11.3.sdk/System/Library/PrivateFrameworks/IOMobileFramebuffer.framework/Versions/A/IOMobileFramebuffer.tbd)
  exports the symbol across arm64 and x86_64 targets. This is ABI presence, not
  proof that an Intel built-in display has a compatible service or power backend.
- [SidePulse's power design](https://github.com/inteliwear/sidepulse/blob/ffb1d3c2f3eed3b7e80e32d7876a7e1d67bd5dfb/docs/design/closed-lid-power.md)
  reports WindowServer watchdog restarts with this exact API on lid closure;
  that implementation was removed. The report lacks a model/OS matrix and
  concerns lid transitions, so it neither disproves open-lid operation nor
  validates any new target. Preserve our no-lid-override boundary.
- [iofb-utils](https://github.com/AAlx0451/iofb-utils) is for iOS 6, not MacBooks;
  exclude it from compatibility evidence despite the matching symbol.

Keyboard evidence with a concrete configuration: TwinKley's own compatibility
table marks M4 MacBook Pro on macOS 26.2 as tested, while M1–M3 are described as
expected and Intel as unknown. This is useful independent CoreBrightness
evidence inside our existing OS range, not a panel-power or full-protocol test.

The SidePulse issue backing the lid-transition concern is
[issue #51](https://github.com/inteliwear/sidepulse/issues/51). It is a negative
scenario report, not a compatibility list; do not generalize it into open-lid
support claims or copy its diagnostic logs.

## Intel local preview (2026-10-20)

The separate x86_64 build targets macOS 13+ for compilation, not a blanket
compatibility promise. It uses DisplayServicesGet/SetBrightness on the unique CGDisplayIsBuiltin
display, retains its UUID for revalidation and requires CanChangeBrightness.
Missing symbols or changed identity fail closed. The old IOKit route was rejected
because nriley documents CoreDisplay overriding it since macOS 10.12.4. This is
an intentionally narrow experimental path, not a claim that all Intel MacBooks
work. Native Intel is required; Rosetta is rejected. No Intel macOS test machine
is currently available. CoreBrightness keyboard support remains runtime checked.

Primary references: [Apple IODisplaySetFloatParameter documentation](https://developer.apple.com/documentation/iokit/1574926-iodisplaysetfloatparameter),
[nriley brightness source](https://github.com/nriley/brightness/blob/master/brightness.c),
and [Lunar's Intel distinction](https://lunar.fyi/faq). Lunar's gamma/mirroring
fallback is deliberately not copied. This preview dims brightness, leaves the
panel powered, and restores if automatic brightness overrides zero.

## Approximate energy scenarios (2026-10-20)

Estimates use analogous panels rather than exact Apple panel measurements.
Statistics therefore offers automatically selected reference scenarios;
the nearest size is now suggested automatically using only the built-in screen
physical size. This is approximate matching, not verified panel identification. Estimates use hours × reference watts.
They exclude keyboard, GPU, charger losses and any extra system-awake energy.
They do not establish net electricity savings versus allowing the Mac to sleep.

- [Innolux N133HCE-EN2 Rev C1, manufacturer's specification mirrored by Panelook](https://www.panelook.com/upload/201905/N133HCE-EN2_Rev.C1_Ver3.0_20180903_201905224131.pdf):
  13.3-inch FHD LED LCD, backlight typical 2.170 W at 100% duty, excluding
  converter loss. This is a backlight reference, not a Retina panel measurement.
  Lower initial brightness or a nonzero brightness floor reduces actual savings.
- [Yang et al., Applied Sciences 12 (2022), 1239, author-hosted paper](https://api.creol.ucf.edu/Publications/16074.pdf):
  15.6-inch mini-LED reference at 200 nits, 1.10 W black to 3.45 W full-white.
  The app's 3.45 W scenario uses full-white content, not a typical-content claim
  or a measured upper bound for Apple HDR panels. This scenario is unavailable
  for Intel dimming, which does not power down the panel electronics.
- [Apple Intel 13-inch MacBook Pro 2020 environmental report](https://www.apple.com/pl/environment/pdf/products/notebooks/13-inch_MacBookPro_PER_May2020.pdf)
  reports whole-system states and cannot supply isolated panel watts.

No verified per-MacBook panel-power catalogue was found. Third-party-hosted old
Apple panel documents do not supply a trustworthy mapping to current models.
Derived size profiles below are extrapolations rather than additional measurements.

Approximate size extrapolation: 14.2/16.2-inch mini-LED profiles use
3.45 W × (diagonal/15.6)^2; LCD backlight profiles use 2.17 W ×
(diagonal/13.3)^2. Equal luminance/efficiency and roughly comparable aspect ratio
are assumptions, not measurements. No claim of increased empirical accuracy.
UI uses a concise approximate label; methodology is retained here.
