# python-app1 — YouTube downloader (yt-dlp)

Small Python wrapper around [`yt-dlp`](https://github.com/yt-dlp/yt-dlp) with two front ends:

- **`ui.py`** — a minimal desktop GUI (Tkinter, no extra dependencies)
- **`downloader.py`** — the command-line interface

![Screenshot of the GUI](screenshot.png)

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
the GUI. `ffmpeg` must be **on your `PATH`** (`where ffmpeg` should print a path) —
audio conversion and video merging both go through it. Run the GUI with `pythonw.exe`
(or rename it to `ui.pyw`) to avoid a console window.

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

The GUI uses a **dark theme by default**; untick **Dark mode** in the bottom-right
corner to switch to the light palette. Native file/message dialogs follow your desktop
theme rather than the app's.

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
