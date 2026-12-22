Arcla @VERSION@, built on **Firefox @FIREFOX@** by the release workflow. It is a draft until the maintainer publishes it.

## Download

| File | For |
|---|---|
| `Arcla-@VERSION@-windows-setup.exe` | Windows (64-bit) installer. |
| `Arcla-@VERSION@-windows.zip` | Windows (64-bit), without installing. Unzip it and run `arcla.exe` in the `arcla` folder. |
| `Arcla-@VERSION@-mac.dmg` | Macs with Apple Silicon (M1 or later), not Intel. |
| `arcla-@VERSION@-win64.complete.mar`, `arcla-@VERSION@-mac.complete.mar`, `update-win64.xml`, `update-mac.xml` | Updates. Arcla reads these by itself; there is nothing to download by hand. |
| `SHA256SUMS.txt` | Checksums of the files above. |

**Help → About Arcla** shows this version, @VERSION@, with "Based on Firefox @FIREFOX@" under it. To websites and add-ons Arcla is Firefox @FIREFOX@.

<!-- windows-unsigned -->
The files are not signed by Microsoft or Apple. On Windows, if SmartScreen warns you, choose **More info**, then **Run anyway**.

[Code signing policy](https://github.com/roee-hersh/arcla/blob/main/docs/code-signing-policy.md): Arcla plans to sign its Windows releases through SignPath Foundation. This release is not signed.
<!-- /windows-unsigned -->
<!-- windows-signed -->
The Windows files are signed. Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org): Windows shows **SignPath Foundation** as the publisher ([code signing policy](https://github.com/roee-hersh/arcla/blob/main/docs/code-signing-policy.md)). If SmartScreen still warns you, check that the publisher it names is SignPath Foundation, then choose **More info** and **Run anyway**. The Mac app is not signed by Apple; see below.
<!-- /windows-signed -->

### Opening it on a Mac the first time

Arcla for Mac has no Apple Developer ID and is not notarized by Apple: its signature is "ad-hoc", which tells macOS the app is whole but not who made it. macOS therefore stops it the first time and has to be told once that you want it:

1. Open the `.dmg` and drag **Arcla** to **Applications**.
2. Open **Arcla** from Applications. macOS says it could not verify the app. Choose **Done** (not **Move to Trash**).
3. Open **System Settings → Privacy & Security**, scroll down to the line about Arcla, and choose **Open Anyway**. Confirm with your password or Touch ID, then **Open**.

On macOS 14 and older, step 3 can be replaced by: Control-click (right-click) **Arcla** in Applications, choose **Open**, then **Open** again.

If macOS still refuses, or says the app is damaged, run this once in Terminal and open Arcla again. It removes the mark macOS puts on downloaded files, and changes nothing else:

```sh
xattr -cr /Applications/Arcla.app
```

After the first time Arcla opens like any other app. The same steps are needed again after installing a newer `.dmg`.

## Updates

- **Windows and Mac:** Arcla checks for updates by itself, downloads them in the background and checks their signature. When one is ready, the sidebar shows **Update ready**, and **Restart** installs it. Arcla installed in Program Files on Windows asks for administrator permission at that point.
- **Mac with Arcla 0.1.5 or older:** those versions cannot update themselves. Their sidebar shows **New Arcla version**, and **Download** opens this page: install this version's `.dmg` by hand once, as above, over the old one. From then on Arcla updates itself.
- Arcla 0.1.0 does not update itself on Windows either: install this version by hand once.
