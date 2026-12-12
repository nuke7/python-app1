# python-app1 — YouTube downloader (yt-dlp)

Small Python wrapper around [`yt-dlp`](https://github.com/yt-dlp/yt-dlp) with two front ends:

- **`ui.py`** — a minimal desktop GUI (Tkinter, no extra dependencies)
- **`downloader.py`** — the command-line interface

<img width="641" height="337" alt="image" src="https://github.com/user-attachments/assets/5c6eaace-6128-4d94-8941-60d1f96b6352" />


## Windows: ready-to-run build

No Python installation needed — every release ships a self-contained Windows bundle:

**[⬇ Download ytdlp-downloader-windows-x64.zip](https://github.com/nuke7/python-app1/releases/latest)** (~90 MB, no installer)

Unzip it anywhere and run `ytdlp-downloader.exe`. ffmpeg is bundled inside the folder,
so audio conversion and MP4 merging work out of the box.

The bundle is built by GitHub Actions on a real Windows runner
([`.github/workflows/windows-build.yml`](.github/workflows/windows-build.yml)) and the
build fails if the produced executable does not pass `ytdlp-downloader.exe --self-test`.
Binaries are published as release assets rather than committed to git, so the repository
history stays small (and GitHub rejects files over 100 MB anyway).

## Requirements

- Python 3.11+ (limited by `yt-dlp`; 3.14+ recommended — its bundled Tk 9 is what the
  dark theme was styled against)
- Python packages:

```bash
pip install -r requirements.txt
```

- System dependencies: `ffmpeg` (required for audio conversion / merging video + audio)
  and Tkinter (bundled with most Python installs, but a separate package on some Linux distros).

On Debian/Ubuntu:

```bash
sudo apt update && sudo apt install ffmpeg python3-tk -y
```

On Windows (PowerShell):

```powershell
winget install Python.Python.3.14
winget install Gyan.FFmpeg
py -3 -m pip install -r requirements.txt
py ui.py
```

Tkinter ships with the python.org installer, so there is nothing extra to install for
the GUI. `ffmpeg` is needed for audio conversion and for merging video + audio; run
`where ffmpeg` to check it is on your `PATH`. Run the GUI with `pythonw.exe` (or rename
it to `ui.pyw`) to avoid a console window.

### ffmpeg without touching PATH

The app also looks for ffmpeg next to itself before falling back to `PATH`, so it can
be shipped alongside the script or a packaged executable. Any of these work:

| Where | Example |
|---|---|
| Next to `ui.py` / the `.exe` | `ui.py` + `ffmpeg.exe` |
| In a `bin/` subfolder | `bin\ffmpeg.exe` |
| In the unpacked release layout | `ffmpeg\bin\ffmpeg.exe` |
| Anywhere, via environment variable | `set FFMPEG_LOCATION=C:\tools\ffmpeg\bin` |

`FFMPEG_LOCATION` accepts either the binary or the directory containing it, and takes
precedence over the bundled locations. If no ffmpeg is found at all, the GUI says so in
the status line instead of failing silently.

### Building the executable yourself

The same layout the release uses, buildable on Windows:

```powershell
pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm --windowed --onedir --name ytdlp-downloader `
  --add-binary "C:\tools\ffmpeg\bin\ffmpeg.exe;." ui.py
```

`dist\ytdlp-downloader\` then holds `ytdlp-downloader.exe` plus an `_internal\` folder
containing Python, Tk and `ffmpeg.exe`. A `--onefile` build also works, but everything is
unpacked to a temp directory on every launch, which makes startup noticeably slower.

## GUI usage

```bash
python3 ui.py
```

1. Paste a video URL.
2. Choose **Video (MP4)** or **Audio only** (and the audio format: `mp3`, `m4a`, `opus`, `wav`, `flac`).
3. Pick an output folder (defaults to `~/Downloads`).
4. Press **Download** — the progress bar shows percentage, transferred size, speed and ETA.

While a download runs, **Cancel** (or <kbd>Esc</kbd>) aborts it and removes the
incomplete `.part` files. The window stays responsive throughout (the download runs in
a background thread), and errors are reported in a dialog instead of a traceback.

The GUI uses a **dark theme by default**; untick **Dark mode** in the top-right corner
to switch to the light palette. On Linux, Tk draws the file and message dialogs itself,
so they follow the palette as well; on Windows and macOS they are native dialogs and
follow the OS theme.

## Command-line usage

Download full video (best available, merged to MP4):

```bash
python downloader.py "https://www.youtube.com/watch?v=VIDEO_ID"
```

Download audio only (default converts to MP3):

```bash
python downloader.py -a "https://www.youtube.com/watch?v=VIDEO_ID"
```

Specify output directory and audio format:

```bash
python downloader.py -a -f m4a -o ~/Downloads "https://www.youtube.com/watch?v=VIDEO_ID"
```

## Notes

- `yt-dlp` supports many options; this script implements a small, convenient wrapper. For advanced usage, consult `yt-dlp --help` or https://github.com/yt-dlp/yt-dlp
- Ensure `ffmpeg` is installed for audio conversion.
- On Python 3.13 and older the bundled Tk is 8.6: the dark palette still applies, but
  the radio/checkbox indicators are drawn with Tk 8.6's older option and look slightly
  different from the Tk 9 screenshots above.
- The GUI is intentionally single-shot: one URL at a time, no download queue.
- Cancelling happens through yt-dlp's progress hooks, so it takes effect within a
  fraction of a second while bytes are flowing. During the initial metadata lookup or
  an ffmpeg post-processing step there is no hook to interrupt, so cancellation waits
  for that step to finish.

## License

Use at your own risk. This tool downloads content; ensure you respect YouTube's terms of service and copyright laws in your jurisdiction.
