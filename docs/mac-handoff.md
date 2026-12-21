# Mac hand-off prompt (DualSlate v0.12.0)

Paste everything below the line into Claude Code on the Mac, in an up-to-date clone of
`Namans12/DualSlate` (`git pull` on `main` first).

---

You are working on **DualSlate** (formerly "Extended Display"): a Galaxy Tab S9 Ultra used as a
true extended display for a Windows PC or a Mac. Repo: this checkout of Namans12/DualSlate.
Read these first:
- README.md;
- CHANGELOG.md, the v0.12.0 and v0.11.0 entries;
- docs/mac.md, docs/protocol.md and docs/signing.md.

## State after the Windows work (done and verified on the tablet)
- **Name and identity:** the app is **DualSlate**. The tablet idle screen shows "DualSlate" with
  "Extended Display" beneath, and the Android app label is DualSlate.
  - The tablet app is **versionName 0.12.0, versionCode 11**. The package id
    `com.heysnap.extdisplay` is unchanged; never change it, because that wipes every saved
    pairing.
  - On Windows, the PC app is `DualSlate.exe` and its publisher is Namans12.
- **Tablet app since v10:**
  - immersive full screen, a gradient idle screen and a new icon;
  - Forget pairing is a button on the idle screen;
  - the decoder is reused across connections;
  - touches on the idle screen are not sent to the computer;
  - it follows an upside-down flip (sensorLandscape).
- **Compatibility:** the wire protocol, pairing, KDF and nonce domains are unchanged. Two optional
  additions are backward-compatible both ways:
  - **Frame-end delimiter (lower delay):** the tablet emits a complete access-unit delimiter at once
    (H.264 `00 00 00 01 09 F0`, HEVC `00 00 00 01 46 01 50`). The Windows sender appends one right
    after each frame, so the tablet decodes it immediately instead of waiting for the next frame.
    That saved about 17 ms per frame. A stream without delimiters, like the Mac's today, decodes
    exactly as before.
  - **UDP parity (smoother Wi-Fi):** `EXUP` packets, one XOR parity per 4 fragments, let the tablet
    rebuild a lost fragment. After a loss it holds the last clean frame until the next keyframe.
    This applies only when the sender sends parity, so the Mac's UDP works as before. See the UDP
    section of docs/protocol.md.
- **Parameter sets:** decoder reuse needs parameter sets before every keyframe. MacHost.swift's
  `AnnexBEncoder` already does that.
- **Text style:** user-facing text uses plain hyphens, not em or en dashes.

## Tasks (in this order; report what you ran and what you saw; never call something untested "working")
1. **Compatibility check, no code changes.**
   - Install the tablet app from the GitHub release: `DualSlate-0.12.0.apk`, with
     `adb install -r`. Never uninstall it.
   - Build and run the Mac app.
   - Check, over USB and Wi-Fi:
     - the picture appears, and Stop returns the tablet to the gradient idle screen with no
       frozen frame;
     - touch, two-finger scroll and right-click;
     - S Pen pressure and hover, with the tablet both normal and upside down;
     - desktop audio;
     - encrypted pairing with a wrong code, the right code and a saved code;
     - a second session in a row.
   - If anything breaks, find the cause before changing code.
2. **Rename the Mac app to DualSlate everywhere a user sees it:**
   - the `.app` in /Applications, the name under its Dock icon, the menu bar or app menu title,
     the window titles, the DMG file name (`DualSlate-<version>.dmg`) and the DMG volume name;
   - the README's Mac section and docs/mac.md.
   - Keep the bundle identifier unless it must change: changing it resets the macOS privacy
     permissions (Screen Recording, Accessibility). Use plain hyphens.
3. **Fix the stale pairing-mismatch text.** It says the code box is "at the top"; the tablet now
   shows a centred code prompt.
4. **Optional, recommended: lower delay on the Mac too.** In `AnnexBEncoder`, after writing each
   frame's NAL units, append the access-unit delimiter for the codec (bytes above).
   - Measure before and after if you can. The tablet already handles it; see
     `completeAudLength` in MainActivity.kt.
   - Don't add it if the Mac stream already carries AUDs in a way that would double them.
5. **Optional: UDP parity on the Mac,** matching the Windows sender (docs/protocol.md). Only if
   the Mac host's UDP path is used in practice; skip it otherwise and say so.
6. **Versions:** in installers/mac/build-dmg.sh, set APP_VERSION to 0.12.0 and REQUIRED_APP_VERSION
   to 11, so the Mac app updates the tablet app over USB like Windows does.
   - The APK it bundles must be signed with the same key as the installed one (see Rules).
   - Simplest: bundle the release's `DualSlate-0.12.0.apk` instead of building one on the Mac.
7. **Build the new Mac app and install it on this Mac.**
   - Build `DualSlate.app` and `DualSlate-0.12.0.dmg` with installers/mac/build-dmg.sh.
   - Install it from the DMG into /Applications. Ask me before removing the old
     "Extended Display.app": its permissions are tied to it.
   - Open DualSlate and grant Screen Recording and Accessibility if macOS asks.
   - Run the task 1 checks again with the installed app, not a dev build: USB and Wi-Fi,
     picture, Stop, touch, S Pen (normal and flipped), audio, pairing.
   - Report what you saw, with screenshots of the tablet (`adb exec-out screencap -p`).
   - Only after I approve, attach the DMG to the GitHub release **v0.12.0**.
8. **Update** CHANGELOG.md (v0.12.0: a Mac section) and docs/mac.md.

## Rules
- Work on a branch and open a PR. Never push to `main` directly, and never merge PRs yourself.
- Ask before anything that deletes data on the tablet or changes my pairing code. Uninstalling
  the tablet app wipes the saved pairing key.
- **APK signing** (docs/signing.md). The shared release key EXISTS (created 2026-12-22; its
  SHA-256 is in docs/signing.md). I copy `%USERPROFILE%\.dualslate` from the Windows PC to
  `~/.dualslate` on the Mac; ask me for it before building an APK.
  - The v0.12.0 APK on the tablet is still signed with the Windows debug key. The first
    key-signed APK needs ONE uninstall of the tablet app, which wipes the saved pairing code.
    Ask me before doing that.
  - Until I say the switch is done, bundle the release's `DualSlate-0.12.0.apk` in the DMG.
  - Check any APK with `apksigner verify --print-certs`: the shared key shows `CN=DualSlate`.
  - If `adb install -r` fails with INSTALL_FAILED_UPDATE_INCOMPATIBLE, stop and ask me. Do not
    uninstall.
- Do not commit build outputs (APK, DMG).
- Do not change the Windows sender, the installer or the tablet app's wire behaviour from the
  Mac session. Write down anything that needs them instead.
