# Arcla on Chromium

The port of Arcla to Chromium. The plan, feature by feature, is in [`docs/chromium-port.md`](../docs/chromium-port.md).

| | |
|---|---|
| `upstream.conf` | the Chromium release it is built on |
| `args.gn` | build settings |
| `scripts/fetch.ps1` | fetch depot_tools and the pinned source into `C:\cr` |
| `scripts/build.ps1` | hooks, `gn gen`, build |
| `patches/` | changes to Chromium's own files (none yet) |
| `src/` | Arcla's new files, copied into the tree (none yet) |
| `test/` | interface tests (none yet) |

## Status

**Milestone 0, done 2026-12-06:** an unchanged Chromium 159.0.8154.59 fetched and built on Windows with these
scripts' steps (6 h 40 min, first build), and `out\Arcla\chrome.exe` starts and loads a page headless.
