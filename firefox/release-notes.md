Arcla @VERSION@, built on **Firefox @FIREFOX@** by the release workflow. It is a draft until the maintainer publishes it.

## Download

| File | For |
|---|---|
| `arcla-@FIREFOX@.en-US.win64.zip` | Windows (64-bit). Unzip it and run `arcla.exe` in the `arcla` folder. |
| `arcla-@FIREFOX@.en-US.win64.installer.exe` | Windows (64-bit) installer. |
| `arcla-@FIREFOX@.en-US.mac.dmg` | Macs with Apple Silicon (M1 or later), not Intel. |
| `arcla-@VERSION@-win64.complete.mar`, `update-win64.xml`, `update-mac.xml` | Updates. Arcla reads these by itself; there is nothing to download by hand. |
| `SHA256SUMS.txt` | Checksums of the files above. |

The files are not signed by Microsoft or Apple. On Windows, if SmartScreen warns you, choose **More info**, then **Run anyway**. On a Mac, drag **Arcla** to **Applications** and before opening it run this once in Terminal:

```sh
xattr -cr /Applications/Arcla.app && codesign --force --deep --sign - /Applications/Arcla.app
```

## Updates

- **Windows:** Arcla checks for updates by itself, downloads them in the background and checks their signature. When one is ready, the sidebar shows **Update ready**, and **Restart** installs it. Arcla installed in Program Files asks for administrator permission at that point.
- **Mac:** the sidebar shows **New Arcla version**, and **Download** opens this page. Install the new `.dmg` as above.
- Arcla 0.1.0 does not update itself: install this version by hand once.
