#!/usr/bin/env python3
"""Simple YouTube downloader using yt-dlp.

Supports downloading full video or audio-only (mp3/m4a). Requires `yt-dlp` Python package
and `ffmpeg` on the system for audio conversion.
"""

import argparse
from pathlib import Path
from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadCancelled


def download(url: str, output_dir: str = '.', audio_only: bool = False, audio_format: str = 'mp3',
             progress_callback=None, quiet: bool = False, should_cancel=None):
    """Download `url` with yt-dlp and return the extracted info dict.

    `progress_callback`, when given, is called with a dict describing progress:
        {'status': 'downloading' | 'finished' | 'converting',
         'percent': float | None, 'downloaded_bytes': int, 'total_bytes': int | None,
         'speed': float | None, 'eta': int | None, 'title': str | None}
    `quiet` suppresses yt-dlp's console output (the GUI uses this).
    `should_cancel` is a callable polled from yt-dlp's hooks; when it returns True the
    download is aborted, incomplete `.part`/`.ytdl` files are removed and
    `yt_dlp.utils.DownloadCancelled` is raised.
    """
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
