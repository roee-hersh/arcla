# Arcla on Firefox: status

Experiment on branch `claude/firefox-base`. The Electron prototype in `src/` is untouched and is only the
visual reference. How the layer is organised and how to build it: [`firefox/README.md`](../firefox/README.md).

**Interim: the first full compile is still running.** Sections marked "stock Firefox" were run against
Mozilla's own 160.0.1 binary with Arcla's interface files injected, not yet against a compiled Arcla.

## Measured so far (4 cores, 15 GB RAM)

| Step | Result |
|---|---|
| Download Firefox 160.0.1 source (781 MB) | 75 s, checksum verified |
| Unpack (4.9 GB) | 53 s |
| `./mach bootstrap` | 2 min 5 s |
| Unmodified full compile, Linux | running: configure passed, 51 min in at the time of writing |
| Configure a Windows cross-build from Linux | passes, 3 min 44 s (2 GB Windows SDK fetched from Microsoft; needs `msitools`) |
| Configure a macOS cross-build from Linux | passes, 39 s (macOS SDK fetched by the build's bootstrap) |

## Interface (stock Firefox + injected layer)

`firefox/test/smoke.py --inject` passes all 11 stages: sidebar-first layout, favorites grid, pinned rows,
centred command bar, anchored address editing, spaces with themes, Clear, hidden sidebar, plain popup
windows, restart persistence.

`firefox/test/web.py --inject` passes: Google shows its normal sign-in form; uBlock Origin installs from
addons.mozilla.org through the site's own button.

## Not done yet

- Compile Arcla itself (branding, patches, component) and rerun both tests on it.
- Windows and macOS cross-compiles beyond the configure step.
