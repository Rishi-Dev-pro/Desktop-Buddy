# Third-Party Licenses & Content Notices — Desktop Buddy v2.0.0

## Software Runtime & Libraries

Desktop Buddy redistributes the following open-source components in standalone Windows releases (`Desktop Buddy.exe`, `DesktopBuddy-Portable-2.0.0-win64.zip`, and `DesktopBuddy-Setup-2.0.0-win64.exe`):

1. **Python 3.12 Runtime & Standard Library**
   - **License:** Python Software Foundation License Version 2 (`PSF-2.0`)
   - **Source:** https://www.python.org/
2. **PySide6 / Qt for Python & Qt 6 Libraries (`PySide6`, `shiboken6`, Qt DLLs & Plugins)**
   - **License:** GNU Lesser General Public License v3.0 (`LGPL-3.0`) / GNU GPL v3.0 (Qt open-source terms)
   - **Redistribution compliance:** Packaged in `onedir` layout with Qt shared libraries dynamically linked in `_internal/PySide6/` so users can inspect or relink compatible Qt libraries. Corresponding LGPL-3.0 terms apply to Qt libraries: https://www.gnu.org/licenses/lgpl-3.0.html and https://www.qt.io/licensing/
3. **Node.js Standalone Runtime (`runtime/node/node.exe`)**
   - **License:** MIT License (with embedded V8, OpenSSL, libuv, zlib, and other OSS notices)
   - **Source & License Text:** https://github.com/nodejs/node/blob/main/LICENSE
4. **OpenSSL (`libcrypto-3*.dll`, `libssl-3*.dll`)**
   - **License:** Apache License 2.0 (`Apache-2.0`)
   - **Source:** https://www.openssl.org/
5. **PyInstaller Bootloader (`runw.exe`)**
   - **License:** GNU GPL v2.0 with PyInstaller Bootloader Exception (allows bundling applications under any license)
   - **Source:** https://pyinstaller.org/
6. **Windows Speech (`WinRT` OneCore / `SAPI5`)**
   - Desktop Buddy uses Windows operating-system TTS APIs dynamically via Qt (`qtexttospeech_winrt.dll`, `qtexttospeech_sapi.dll`). No proprietary Microsoft speech voicebanks or commercial voice actor datasets are bundled or redistributed.

---

## Companion Artwork & Intellectual Property Notice

> **Software Licenses vs. Character Artwork IP:** The open-source software licenses listed above (`PSF-2.0`, `LGPL-3.0`, `MIT`, `Apache-2.0`, `GPL-2.0`) govern **only** the software runtime and libraries. They do **not** apply to or grant redistribution rights for third-party fictional characters or artwork.

- **Desktop Buddy Original Companions:** *Mochi*, *Byte*, *Bubbles*, *Boo*, *cutie gadhi*, *Snowball* (`snowman`), *Yuki*, *Ginger*, *Peppermint*, *Lumi*, and *Holly* are Desktop Buddy project creations.
- **Unofficial Fan-Tribute Characters:**
  - *Shinobu Kocho*, *Mitsuri Kanroji*, *Obanai Iguro*, *Giyu Tomioka*, *Tanjiro Kamado*, and *Nezuko Kamado* are unofficial fan-tribute companions inspired by *Demon Slayer: Kimetsu no Yaiba* (© Koyoharu Gotoge / Shueisha / Aniplex / ufotable).
  - *Steve* (`minecraft_steve`) is an unofficial fan-tribute blocky companion inspired by *Minecraft* (© Mojang AB / Microsoft).
- **Independent Fan-Made Project / No Affiliation / No License Grant:** Desktop Buddy is an independent, fan-made application and is **not** affiliated with, sponsored by, licensed by, or endorsed by Koyoharu Gotoge, Shueisha, Aniplex, ufotable, Mojang AB, or Microsoft. No official anime voicebanks or copyrighted game/studio assets are included or redistributed. This notice does not create or imply any intellectual property license or official permission for third-party characters or artwork; rightsholders may request removal or replacement of tribute characters at any time.
