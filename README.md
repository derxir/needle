# Needle

Needle saves one YouTube or YouTube Music track at a time as MP3 or M4A on macOS. Only download audio you have permission to save.

## Using Needle

1. Open **Applications → Needle**. Paste a video or track URL. If the URL includes a playlist, Needle saves only the selected video.
2. Choose **MP3** or **M4A**. Use **Change…** to choose a destination. The default is `~/Music/Needle`. Needle remembers the format and folder.
3. Click **Save audio**. A spinner shows the download stage. The conversion bar displays a percentage when the track duration is known.
4. Click **Show in Finder** to locate the saved file. Existing files keep their names. New copies receive a suffix such as ` (2)`.

## Design and workflow

```text
SwiftUI window (Needle.swift)
    │ launches a Python helper for each save
    ▼
save.py → validate link → yt-dlp + Node → temporary audio
    │                                         │
    │                                      FFmpeg
    │                                         ▼
    └── progress and result to SwiftUI ← tagged MP3 or M4A
```

- **Interface.** The SwiftUI window owns the form and status. It launches the helper off the main thread and sends UI updates to the main queue. Only one save runs at a time.
- **Download.** The helper validates the host and video ID, strips playlist parameters and rejects live streams. yt-dlp requests the best available audio stream and falls back to a combined stream. Node handles YouTube JavaScript challenges.
- **Conversion.** FFmpeg removes video, writes title, artist and source URL tags, and encodes MP3 with LAME. For M4A it copies an existing M4A stream or converts to AAC. The helper divides the FFmpeg output timestamp by the track duration and reserves 100% for successful conversion.
- **Saving.** A temporary directory inside the destination keeps intermediate files on the same volume. The helper sanitizes the title, reserves an unused name and moves the finished file into place. Normal exits and handled errors clean up temporary files.
- **Process communication.** With `--progress`, stdout carries lines such as `CONVERT 42` or `CONVERT -` for unknown duration. A successful exit returns the final file path. Expected failures return a nonzero exit code and a message. The UI does not display stderr. There is currently no cancel button.

## Build from source

Run the commands below in the **NeedleSource** directory. The build was tested on Apple silicon with Xcode Command Line Tools, uv-managed Python 3.12 and Node 24. On a new Mac, install the command line tools with `xcode-select --install` and install uv and Node with `brew install uv node` if you use Homebrew. This Mac already has the tools.

### Set up and test

```sh
uv python install 3.12
uv sync --locked
uv run ruff check
uv run ruff format --check
uv run pytest -q
```

Open this directory in VS Code for Ruff formatting, Pylance and pytest discovery. Press F5 and choose **Needle · Save a track** to debug the Python helper. The tests use synthetic audio and run offline.

### Run a development build

```sh
./build.sh
open ../Needle.app
```

Quit any running copy before testing. This build reuses a local Python environment. Edit the source files here because rebuilding replaces the copies inside the app. Refresh the development runtime after changing dependencies with `UV_PROJECT_ENVIRONMENT=../Needle.app/Contents/Resources/env uv sync --locked --no-dev`.

### Package a standalone app

```sh
./package.sh
codesign --verify --strict --verbose .build/latest/Needle.app
```

The script builds the Swift executable, bundles Python, locked runtime packages, FFmpeg, Node and the icon, then signs the app locally. It uses Node from PATH or the bundled ChatGPT executable. To select another standalone Node binary, run `NODE_BINARY=/absolute/path/to/node ./package.sh`. Each run creates a fresh staging directory under `.build` and updates the `latest` link.

## Install or update

1. Quit Needle with **Command-Q**. Package the app using the previous section.
2. Run `open -R "$PWD/.build/latest/Needle.app"` to reveal the packaged application in Finder.
3. Drag **Needle.app** into **Applications**. When updating, select **Replace** for the old Needle copy. Authenticate if macOS asks.
4. Run the checks below, then open Needle from Applications or Spotlight.

```sh
codesign --verify --strict --verbose /Applications/Needle.app
open /Applications/Needle.app
```

The installed copy runs independently of the source folder. Rebuilding the development copy leaves the installed app unchanged. The signature is ad hoc for local use. Distribution to other Macs would require separate signing and notarization work.

## Troubleshooting

- **Download fails.** Check that the link opens a single available video and that the Mac is online. YouTube can reject individual streams.
- **Save fails.** Choose a writable destination with enough space for both the download and converted file.
- **Need more detail?** Run the helper from the source directory to see terminal diagnostics. Replace the example URL with your own link.

```sh
uv run python save.py --progress -- 'https://youtu.be/VIDEO_ID' mp3 "$HOME/Music/Needle"
```

To uninstall, quit Needle and move `/Applications/Needle.app` to the Trash. Your saved music stays in the destination folder.
