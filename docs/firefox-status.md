# Arcla on Firefox: status

Experiment on branch `claude/firefox-base`. The Electron prototype in `src/` is untouched and is only the visual reference.

## Now

- Firefox 160.0.1 source downloaded (781 MB, 75 s), checksum verified, unpacked (4.9 GB).
- `./mach bootstrap` finished in 2 min 5 s.
- Unmodified full compile for Linux: **running** (configure passed).
- Layer skeleton in `firefox/`: version pin, mozconfigs, fetch / apply / build / package / run scripts.

Nothing below the compile has been run yet.
