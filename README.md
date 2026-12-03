# Screen Scribe

A macOS menu-bar app that captures parts of your screen and turns them into one editable Markdown file using on-device OCR (Apple Vision, with Tesseract as a fallback). It needs no account or API key, and nothing is uploaded.

It works over full-screen apps too: open the menu-bar icon while reading a full-screen browser tab and capture right there.

> Status: early development. Capture, OCR, and saving a session of captures as Markdown work.

## Use

1. Click the Screen Scribe icon in the menu bar → **Capture Region** (or **Show Panel** → **Capture**).
2. Drag over the area you want. Esc cancels.
3. The session window opens with the text as Markdown. Pick a **Format** per capture (Auto, Text, or Code) and edit it if needed.
4. Capture more; each one is added to the session list. **Delete Capture** removes one.
5. **Save Session As…** writes everything to one `.md` file (one section per capture) and ends the session. **Copy All** copies it instead. **Discard Session** deletes the session's captures.

Screenshots are temporary: they're kept only while the session is open, in a private temp folder that only your user account can open, and deleted when you save or discard the session, delete a capture, or quit. Only the `.md` you save is kept. Close the session window to hide it; menu bar → **Show Session** brings it back.

The first capture asks for **Screen Recording** permission (System Settings → Privacy & Security → Screen Recording). Quit and reopen the app after allowing it.

## Development setup

```bash
brew install uv tesseract   # tesseract is only the fallback OCR engine
uv sync
uv run screen-scribe
```

When run this way, the Screen Recording permission belongs to the app you launched it from (Terminal or VS Code).

## Build the app

```bash
sh packaging/build.sh      # → packaging/ScreenScribe.app
open packaging/ScreenScribe.app
```

`build.sh` signs the app with a local code-signing certificate named **Screen Scribe Dev**, so macOS keeps the Screen Recording permission across rebuilds. Create it once in Keychain Access → Certificate Assistant → Create a Certificate… (Identity Type: Self-Signed Root, Certificate Type: Code Signing). Without it, the build still works but macOS asks for permission again after every rebuild.



