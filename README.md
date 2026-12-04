# Screen Scribe

Screen Scribe is a menu-bar app for macOS. You drag over any part of your screen (a web page, a PDF, a video, code in someone else's slides) and it turns the text there into Markdown you can edit and save.
Several captures taken in a row are saved together as one `.md` file.

- **Private:** the text is read on your own Mac by Apple's built-in text recognition. Your screenshots and text never leave your computer, and you don't need an account.
- **Works over full-screen apps:** capture from a full-screen browser tab or video without leaving it.
- **Code-aware:** each capture can be read as **Auto** (paragraphs, lists and code blocks detected for you), **Text**, or **Code** (kept exactly as laid out, indentation included).
- **No screenshots kept:** images exist only while a session is open and are deleted when you save, discard or quit. Only the `.md` file you save is kept.

> **Status:** early version (0.1.0). It works, but expect rough edges. OCR can still misread some symbols, so check the text before saving.

## Requirements

| | |
|---|---|
| **macOS** | 14.4 (Sonoma) or later |
| **Mac** | Apple silicon (M1 or newer). Intel Macs are not supported yet. |
| **Windows / Linux** | Not supported. See [Other platforms](#other-platforms). |

## Install

1. **[Download Screen Scribe](../../releases/latest/download/Screen-Scribe.dmg)** (or use the link you were sent). The file `Screen-Scribe.dmg` goes to your Downloads folder. Release notes and earlier versions are on the [Releases page](../../releases).
2. **Open the `.dmg`** (double-click it in Downloads). In the window that appears, **drag Screen Scribe onto the Applications folder**.
3. **Eject the disk image** (the ⏏ button next to "Screen Scribe" in Finder's sidebar). You can then delete the `.dmg`.

### First launch: allow it to open

Screen Scribe isn't notarized by Apple (that needs a paid Apple Developer account), so macOS blocks it the first time. You only do this once.

**macOS 15 (Sequoia) and later:**
1. Open **Applications** and double-click **Screen Scribe**. macOS says it can't verify the app. Click **Done**.
2. Open **System Settings → Privacy & Security** and scroll down to **Security**.
3. Next to *"Screen Scribe" was blocked to protect your Mac*, click **Open Anyway**, then enter your Mac password.
4. Click **Open** in the final dialog.

**macOS 14 (Sonoma):** in Applications, **Control-click** (or right-click) **Screen Scribe**, choose **Open**, then click **Open** again.

Only do this for a copy you got from someone you trust.

### Find it in the menu bar

Screen Scribe has **no Dock icon**. At launch it shows a small floating **toolbar** (see [Use](#use)); closing the toolbar doesn't quit the app. Look for its icon (a dashed square with lines of text) at the top right of your screen, in the menu bar.

Can't see it?
- On a MacBook with a camera notch, icons can be hidden behind the notch when the menu bar is full. Quit a few other menu-bar apps, or hold ⌘ and drag icons to make room.
- On macOS 26 and later, check **System Settings → Menu Bar** and make sure Screen Scribe is allowed.

### Allow Screen Recording

macOS needs your permission before any app can read the screen.
1. Click the menu-bar icon → **Capture Region** and drag over some text.
2. When macOS asks, click **Open System Settings** and turn on **Screen Scribe** under **Screen Recording** (it may be called **Screen & System Audio Recording**).
3. When asked, choose **Quit & Reopen**. If you aren't asked, quit Screen Scribe from its menu and open it again.

If a capture comes out as only your wallpaper or a blank area, the permission isn't on yet.

## Use

1. Click **Capture** on the toolbar (or menu-bar icon → **Capture Region**). Drag over the text you want. Press **Esc** (or just click without dragging) to cancel.
2. The **session window** opens with the text as Markdown. Choose a **Format** for this capture (Auto, Text or Code) and fix anything OCR got wrong.
3. Keep capturing: each capture is added to the list on the left. Click one to edit it; **Delete Capture** removes it.
4. When you're done:
   - **Save Session As…** saves everything as one `.md` file, with one section per capture, and ends the session.
   - **Copy All** copies the same Markdown to the clipboard instead.
   - **Discard Session** throws the session away.

**The toolbar** floats over every app, including full-screen ones:
- **⠿** drag it anywhere (by the dots or any empty part). It stays where you leave it, even after a restart.
- **Capture** starts a capture. The toolbar hides while you select and fades back afterwards.
- **Session** (with the number of captures) opens the session window.
- **Status:** *Ready*, *Reading…* while text is being recognised, *Captured* for a moment when it's done, or *OCR failed* (open the session to see which capture).
- **✕** hides the toolbar; menu bar → **Show Panel** brings it back.

Closing the session window only hides it; the toolbar's **Session** button or menu bar → **Show Session** brings it back. **Quit Screen Scribe** in the menu warns you if the session hasn't been saved or copied.

Tips:
- For code, pick **Code**: it keeps the exact lines and indentation.
- Capture one column at a time. Side-by-side panes get mixed together row by row.
- The saved file opens in any Markdown editor (VS Code, Obsidian, Typora…) or as plain text.

## Privacy

- Text recognition is done on your Mac by Apple Vision. Screen Scribe makes no network connections.
- Screenshots are stored only while a session is open, in a temporary folder that only your macOS user can open. They're deleted when you save or discard the session, delete a capture, or quit. Leftovers from a crash are deleted the next time it starts.
- Captured text is shown only in the session window, copied when you click **Copy All**, or written where you choose to save it. It's never logged.

## Update or uninstall

**Update:** quit Screen Scribe (menu-bar icon → **Quit Screen Scribe**), then install the new `.dmg` the same way and choose **Replace**. If captures show only your wallpaper afterwards, turn Screen Scribe off and on again under Screen Recording.

**Uninstall:**
1. Quit Screen Scribe and drag it from Applications to the Trash.
2. Optionally, remove it from **System Settings → Privacy & Security → Screen Recording** (select it and click **−**).

Apart from the `.md` files you saved, Screen Scribe keeps only one small preferences file with the toolbar's position (`~/Library/Preferences/dev.screenscribe.Screen Scribe.plist`). To remove it too: `defaults delete "dev.screenscribe.Screen Scribe"`.

## Other platforms

Screen Scribe is **macOS-only** for now. The core (Qt interface, OCR with a [Tesseract](https://tesseract-ocr.github.io/tessdoc/) fallback, the Markdown conversion) is cross-platform Python. But the parts that make it work well are macOS-specific:
- the menu-bar app and showing over full-screen apps (Spaces), which use AppKit;
- the default OCR engine, which is Apple Vision;
- packaging and signing, and the Screen Recording permission.

A Windows version would need Windows' own OCR engine, its own capture and window handling, and an installer. A Linux version would also have to deal with Wayland's screen-capture restrictions. Neither is planned yet. Running from source on Windows or Linux may partly work with Tesseract, but it is untested.

## Development

### Set up

Requires macOS, [Homebrew](https://brew.sh) and Git.

```bash
brew install uv tesseract     # tesseract is only the fallback OCR engine
git clone <this repository's URL>
cd screen-scribe
uv sync                       # creates .venv with Python 3.12 and all dependencies
uv run screen-scribe          # start the app (the menu-bar icon appears)
```

When you run it like this, the Screen Recording permission belongs to the app you started it from (Terminal or VS Code), not to Screen Scribe. Python loads the code once at start, so **restart after every change**: Ctrl+C in the terminal quits cleanly.

Useful extras:
- `uv run python -m screen_scribe.ocr image.png [--engine vision|tesseract]` runs OCR on one image and prints the text.
- `SCREEN_SCRIBE_OCR_ENGINE=tesseract uv run screen-scribe` forces the slower fallback engine.

### Test

```bash
uv run pytest
```

The tests cover the logic that needs no screen: Markdown conversion, rebuilding lines and indentation from OCR boxes, sessions and their temporary files, and atomic saving. They use made-up text only. Please don't add real screenshots to the repository.

### Build the app

```bash
sh packaging/build.sh         # → packaging/ScreenScribe.app (a few minutes)
open packaging/ScreenScribe.app
```

`build.sh` signs the app with a code-signing certificate named **Screen Scribe Dev**, so macOS keeps the Screen Recording permission across rebuilds. Create it once: Keychain Access → Certificate Assistant → Create a Certificate… → Name *Screen Scribe Dev*, Identity Type *Self-Signed Root*, Certificate Type *Code Signing*. The first signing asks for your Mac login password; choose **Always Allow**. Without the certificate the build still works, but macOS asks for permission again after every rebuild.

The app is built for the Mac you build on (Apple silicon here).

### Make a release

```bash
sh packaging/build.sh
sh packaging/make_dmg.sh      # → packaging/Screen-Scribe.dmg
```

The version comes from `pyproject.toml`; keep `--macos-app-version` in `packaging/pysidedeploy.spec` the same. Test the `.dmg` on your own Mac, push a version tag (`git tag -a v0.1.0 -m "…" && git push origin v0.1.0`), then publish a release for it with the `.dmg` attached. Either use GitHub's website (repository → **Releases** → **Draft a new release** → choose the tag → drag the `.dmg` in → **Publish release**), or the GitHub CLI: `gh release create v0.1.0 packaging/Screen-Scribe.dmg`. Always attach it as `Screen-Scribe.dmg`: the README's download link depends on that exact name.

### Project layout

```text
src/screen_scribe/
  app.py        the app's logic: capture flow, OCR results, toolbar status
  overlay.py    the drag-to-select overlay
  macos.py      AppKit tweaks (Spaces, window levels, menu-bar-only app)
  toolbar.py    the floating toolbar (drawing and dragging)
  icons.py      the bracket-and-lines glyph: app icon, menu-bar icon, toolbar
  tray.py       menu-bar icon and menu
  ocr.py        OCR engines (Apple Vision, Tesseract) and layout from line boxes
  workers.py    OCR on a background thread
  markdown.py   OCR text → Markdown; combining a session
  session.py    sessions, captures, temporary image files
  review.py     the session window
packaging/      build.sh, make_dmg.sh, pyside6-deploy settings, app icon
tests/          pytest tests
```

### Known limitations

- OCR slips on some symbols (`@` → `a`, `//` → `I/`, dots inside code).
- Extra spaces inside one OCR piece collapse to one; a line with a single character can be dropped.
- Two-column layouts are merged row by row.
- Auto format guesses code blocks from patterns. When it guesses wrong, switch to Code or Text.

## License

Screen Scribe is released under the [MIT License](LICENSE): you may use, copy, change and share it, including in your own projects, as long as you keep the copyright and license notice.

The packaged app also contains third-party software under its own licenses, notably [Qt for Python / PySide6](https://doc.qt.io/qtforpython-6/licenses.html) (LGPLv3), [PyObjC](https://github.com/ronaldoussoren/pyobjc) (MIT) and the Python runtime ([PSF License](https://docs.python.org/3/license.html)).
