#!/usr/bin/env python3
"""Simple YouTube downloader using yt-dlp.

Supports downloading full video or audio-only (mp3/m4a). Requires `yt-dlp` Python package
and `ffmpeg` on the system for audio conversion (or bundled next to this file / the
executable, see `find_ffmpeg`).
"""

import argparse
import os
import shutil
import sys
from pathlib import Path
from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadCancelled


def _ffmpeg_names():
    """Binary names to look for; Windows builds ship ffmpeg.exe."""
    return ('ffmpeg.exe', 'ffmpeg') if os.name == 'nt' else ('ffmpeg',)


def _ffmpeg_in(base: Path):
    """Look for ffmpeg inside `base`, its `bin/` or its `ffmpeg/bin/` subdirectory."""
    for name in _ffmpeg_names():
        for candidate in (base / name, base / 'bin' / name, base / 'ffmpeg' / 'bin' / name):
            if candidate.is_file():
                return str(candidate)
    return None


def find_ffmpeg():
    """Return the path of a locally available ffmpeg binary, or None.

    Checked in order: the `FFMPEG_LOCATION` environment variable (a binary or a
    directory containing it), then directories beside this script and beside the
    running interpreter (which covers a PyInstaller bundle and a hand-made folder),
    including the `ffmpeg/bin/` layout of the official Windows builds.

    Returning None is fine: yt-dlp then falls back to searching `PATH`.
    """
    env_location = os.environ.get('FFMPEG_LOCATION')
    if env_location:
        path = Path(env_location).expanduser()
        if path.is_file():
            return str(path)
        found = _ffmpeg_in(path)
        if found:
            return found

    # Note: sys.executable is intentionally not resolved, so a virtualenv's own
    # bin/ directory is searched rather than the symlink target's directory.
    bases = [Path(__file__).resolve().parent, Path(sys.executable).parent]
    meipass = getattr(sys, '_MEIPASS', None)  # PyInstaller one-file extraction dir
    if meipass:
        bases.append(Path(meipass))

    for base in dict.fromkeys(bases):  # de-duplicate, keep priority order
        found = _ffmpeg_in(base)
        if found:
            return found
    return None


def ffmpeg_available() -> bool:
    """True when ffmpeg can be found: bundled, via $FFMPEG_LOCATION, or on PATH."""
    return find_ffmpeg() is not None or shutil.which('ffmpeg') is not None


def download(url: str, output_dir: str = '.', audio_only: bool = False, audio_format: str = 'mp3',
             progress_callback=None, quiet: bool = False, should_cancel=None,
             ffmpeg_location=None):
    """Download `url` with yt-dlp and return the extracted info dict.

    `progress_callback`, when given, is called with a dict describing progress:
        {'status': 'downloading' | 'finished' | 'converting',
         'percent': float | None, 'downloaded_bytes': int, 'total_bytes': int | None,
         'speed': float | None, 'eta': int | None, 'title': str | None}
    `quiet` suppresses yt-dlp's console output (the GUI uses this).
    `should_cancel` is a callable polled from yt-dlp's hooks; when it returns True the
    download is aborted, incomplete `.part`/`.ytdl` files are removed and
    `yt_dlp.utils.DownloadCancelled` is raised.
    `ffmpeg_location` points yt-dlp at a specific ffmpeg binary/directory; by default
    `find_ffmpeg()` is used and falls back to `PATH`.
    """
    if ffmpeg_location is None:
        ffmpeg_location = find_ffmpeg()

    outdir = Path(output_dir).expanduser()
    outdir.mkdir(parents=True, exist_ok=True)
    outtmpl = str(outdir / '%(title)s [%(id)s].%(ext)s')

    def emit(event: dict) -> None:
        if progress_callback is not None:
            progress_callback(event)

    partial_paths = set()

    def check_cancel() -> None:
        if should_cancel is not None and should_cancel():
            raise DownloadCancelled('Download cancelled.')

    def progress_hook(d: dict) -> None:
        check_cancel()
        for key in ('tmpfilename', 'filename'):
            path = d.get(key)
            if path:
                partial_paths.add(path)
        done = d.get('downloaded_bytes') or 0
        total = d.get('total_bytes') or d.get('total_bytes_estimate')
        percent = (done / total * 100.0) if total else None
        emit({
            'status': 'finished' if d.get('status') == 'finished' else 'downloading',
            'percent': percent,
            'downloaded_bytes': done,
            'total_bytes': total,
            'speed': d.get('speed'),
            'eta': d.get('eta'),
            'title': (d.get('info_dict') or {}).get('title'),
        })

    def postprocessor_hook(d: dict) -> None:
        check_cancel()
        emit({
            'status': 'converting',
            'percent': 100.0,
            'title': (d.get('info_dict') or {}).get('title'),
        })

    ydl_opts = {
        'outtmpl': outtmpl,
        'noplaylist': True,
        'quiet': quiet,
        'noprogress': quiet,
        'no_warnings': True,
        'ignoreerrors': False,
        'writesubtitles': False,
        'progress_hooks': [progress_hook],
        'postprocessor_hooks': [postprocessor_hook],
    }
    if ffmpeg_location:
        ydl_opts['ffmpeg_location'] = ffmpeg_location

    if audio_only:
        ydl_opts.update({
            'format': 'bestaudio/best',
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': audio_format,
                'preferredquality': '192',
            }],
        })
    else:
        ydl_opts.update({
            'format': 'bestvideo+bestaudio/best',
            'merge_output_format': 'mp4',
        })

    with YoutubeDL(ydl_opts) as ydl:
        try:
            info = ydl.extract_info(url, download=True)
        except DownloadCancelled:
            _remove_partials(partial_paths)
            raise
    return info


def _remove_partials(paths) -> None:
    """Delete incomplete yt-dlp temp files left behind by a cancelled download."""
    for raw in paths:
        path = Path(raw)
        if path.suffix not in ('.part', '.ytdl'):
            continue
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass


def main():
    p = argparse.ArgumentParser(description='Download YouTube video or audio using yt-dlp')
    p.add_argument('url', help='YouTube video URL')
    p.add_argument('-o', '--output', default='.', help='Output directory (default: current dir)')
    p.add_argument('-a', '--audio', action='store_true', help='Download audio only (convert to mp3 by default)')
    p.add_argument('-f', '--format', default='mp3', help='Audio format when using --audio (mp3, m4a, etc.)')
    args = p.parse_args()

    try:
        info = download(args.url, output_dir=args.output, audio_only=args.audio, audio_format=args.format)
        title = info.get('title') if isinstance(info, dict) else None
        print('Download finished:', title or 'unknown')
    except Exception as e:
        print('Error:', e)


if __name__ == '__main__':
    main()
