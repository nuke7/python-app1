# python-app1 — YouTube downloader (yt-dlp)

Small Python wrapper around [`yt-dlp`](https://github.com/yt-dlp/yt-dlp) with two front ends:

- **`ui.py`** — a minimal desktop GUI (Tkinter, no extra dependencies)
- **`downloader.py`** — the command-line interface

![Screenshot of the GUI](screenshot.png)

## Requirements

- Python 3.8+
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

## GUI usage

```bash
python3 ui.py
```

1. Paste a video URL.
2. Choose **Video (MP4)** or **Audio only** (and the audio format: `mp3`, `m4a`, `opus`, `wav`, `flac`).
3. Pick an output folder (defaults to `~/Downloads`).
4. Press **Download** — the progress bar shows percentage, transferred size, speed and ETA.

The window stays responsive while downloading (the download runs in a background thread),
and errors are reported in a dialog instead of a traceback.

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
- The GUI is intentionally single-shot: one URL at a time, no download queue or cancel button.

## License

Use at your own risk. This tool downloads content; ensure you respect YouTube's terms of service and copyright laws in your jurisdiction.
