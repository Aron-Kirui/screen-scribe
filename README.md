# Screen Scribe

A macOS menu-bar app that captures a selected part of your screen and turns it into an editable Markdown file using local OCR (Tesseract). It needs no account or API key, and nothing is uploaded.

It works over full-screen apps too: open the menu-bar icon while reading a full-screen browser tab and capture right there.

> Status: early development. Region capture to PNG works; OCR and Markdown export are next.

## Use

1. Click the Screen Scribe icon in the menu bar → **Capture Region** (or **Show Panel** → **Capture**).
2. Drag over the area you want. Esc cancels.
3. The image is saved to `~/Pictures/Screen Scribe/`.

The first capture asks for **Screen Recording** permission (System Settings → Privacy & Security → Screen Recording). Quit and reopen the app after allowing it.

## Development setup

```bash
brew install uv tesseract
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
