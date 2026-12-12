#!/usr/bin/env python3
"""Minimal single-shot desktop GUI for downloader.py (Tkinter, stdlib only).

Run with:  python3 ui.py
Paste a URL, pick video or audio-only, press Download.
"""

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from downloader import download

AUDIO_FORMATS = ['mp3', 'm4a', 'opus', 'wav', 'flac']


def default_output_dir() -> str:
    """Prefer ~/Downloads when it exists, otherwise the current directory."""
    downloads = Path.home() / 'Downloads'
    return str(downloads if downloads.is_dir() else Path.cwd())


def human_bytes(n) -> str:
    if not n:
        return '?'
    size = float(n)
    for unit in ('B', 'KB', 'MB', 'GB'):
        if size < 1024:
            return f'{size:.1f} {unit}'
        size /= 1024
    return f'{size:.1f} TB'


def human_eta(seconds) -> str:
    if not seconds:
        return '--:--'
    minutes, secs = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f'{hours}:{minutes:02d}:{secs:02d}'
    return f'{minutes}:{secs:02d}'


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('yt-dlp downloader')
        self.minsize(580, 0)
        self.events: queue.Queue = queue.Queue()
        self._worker: threading.Thread | None = None
        self._build_widgets()
        self.after(100, self._poll_events)

    # ---------------------------------------------------------------- layout
    def _build_widgets(self) -> None:
        outer = ttk.Frame(self, padding=12)
        outer.grid(row=0, column=0, sticky='nsew')
        outer.columnconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)

        ttk.Label(outer, text='Video URL').grid(row=0, column=0, sticky='w')
        self.url_var = tk.StringVar()
        self.url_entry = ttk.Entry(outer, textvariable=self.url_var, width=58)
        self.url_entry.grid(row=1, column=0, sticky='we', pady=(2, 10))

        mode_frame = ttk.Frame(outer)
        mode_frame.grid(row=2, column=0, sticky='we', pady=(0, 10))
        mode_frame.columnconfigure(2, weight=1)
        self.mode = tk.StringVar(value='video')
        ttk.Radiobutton(mode_frame, text='Video (MP4)', value='video',
                        variable=self.mode, command=self._sync_format).grid(row=0, column=0, sticky='w', padx=(0, 12))
        ttk.Radiobutton(mode_frame, text='Audio only', value='audio',
                        variable=self.mode, command=self._sync_format).grid(row=0, column=1, sticky='w')
        ttk.Label(mode_frame, text='Audio format:').grid(row=0, column=3, sticky='e')
        self.format_var = tk.StringVar(value='mp3')
        self.format_box = ttk.Combobox(mode_frame, textvariable=self.format_var,
                                       values=AUDIO_FORMATS, state='disabled', width=6)
        self.format_box.grid(row=0, column=4, sticky='e', padx=(6, 0))

        ttk.Label(outer, text='Save to').grid(row=3, column=0, sticky='w')
        out_frame = ttk.Frame(outer)
        out_frame.grid(row=4, column=0, sticky='we', pady=(2, 12))
        out_frame.columnconfigure(0, weight=1)
        self.out_var = tk.StringVar(value=default_output_dir())
        ttk.Entry(out_frame, textvariable=self.out_var).grid(row=0, column=0, sticky='we')
        ttk.Button(out_frame, text='Browse…', command=self._browse).grid(row=0, column=1, padx=(6, 0))

        action = ttk.Frame(outer)
        action.grid(row=5, column=0, sticky='we')
        action.columnconfigure(1, weight=1)
        self.download_btn = ttk.Button(action, text='Download', command=self._start)
        self.download_btn.grid(row=0, column=0, padx=(0, 10))
        self.progress = ttk.Progressbar(action, mode='determinate', maximum=100)
        self.progress.grid(row=0, column=1, sticky='we')

        self.status = tk.StringVar(value='Ready.')
        ttk.Label(outer, textvariable=self.status).grid(row=6, column=0, sticky='we', pady=(10, 0))

        self.url_entry.focus_set()
        self.bind('<Return>', lambda _event: self._start())

    def _sync_format(self) -> None:
        state = 'readonly' if self.mode.get() == 'audio' else 'disabled'
        self.format_box.configure(state=state)

    def _browse(self) -> None:
        chosen = filedialog.askdirectory(initialdir=self.out_var.get() or str(Path.cwd()))
        if chosen:
            self.out_var.set(chosen)

    # --------------------------------------------------------------- actions
    def _start(self) -> None:
        if self._worker is not None and self._worker.is_alive():
            return
        url = self.url_var.get().strip()
        if not url:
            messagebox.showwarning('Missing URL', 'Paste a video URL first.')
            return

        outdir = self.out_var.get().strip() or '.'
        audio_only = self.mode.get() == 'audio'
        audio_format = self.format_var.get()

        self.download_btn.configure(state='disabled')
        self.progress.configure(value=0)
        self.status.set('Starting…')

        self._worker = threading.Thread(
            target=self._run_download,
            args=(url, outdir, audio_only, audio_format),
            daemon=True,
        )
        self._worker.start()

    def _run_download(self, url: str, outdir: str, audio_only: bool, audio_format: str) -> None:
        """Worker thread: never touch widgets here, only post events."""
        try:
            info = download(url, output_dir=outdir, audio_only=audio_only,
                            audio_format=audio_format,
                            progress_callback=self.events.put, quiet=True)
        except Exception as exc:  # noqa: BLE001 - surface any yt-dlp failure to the user
            self.events.put({'status': 'error', 'message': str(exc)})
            return
        title = info.get('title') if isinstance(info, dict) else None
        self.events.put({'status': 'done', 'title': title, 'output_dir': outdir})

    # ---------------------------------------------------------------- events
    def _poll_events(self) -> None:
        latest = None
        while True:
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                break
            if event.get('status') in ('done', 'error'):
                self._finish(event)
                latest = None
            else:
                latest = event
        if latest is not None:
            self._show_progress(latest)
        self.after(100, self._poll_events)

    def _show_progress(self, event: dict) -> None:
        if event.get('status') in ('finished', 'converting'):
            self.progress.configure(value=100)
            self.status.set('Download complete, finalising…' if event['status'] == 'finished'
                            else 'Converting audio…')
            return

        percent = event.get('percent')
        downloaded = human_bytes(event.get('downloaded_bytes'))
        if percent is None:
            # Total size unknown until yt-dlp reports it.
            self.status.set(f'Downloading… {downloaded}')
            return

        self.progress.configure(value=percent)
        total = human_bytes(event.get('total_bytes'))
        speed = event.get('speed')
        speed_text = f'{human_bytes(speed)}/s' if speed else '—'
        self.status.set(
            f'Downloading {percent:5.1f}%   {downloaded} / {total}   '
            f'{speed_text}   ETA {human_eta(event.get("eta"))}'
        )

    def _finish(self, event: dict) -> None:
        self.download_btn.configure(state='normal')
        if event.get('status') == 'error':
            self.progress.configure(value=0)
            self.status.set(f'Failed: {event.get("message", "unknown error")}')
            messagebox.showerror('Download failed', event.get('message') or 'Unknown error')
            return

        self.progress.configure(value=100)
        title = event.get('title') or 'unknown title'
        self.status.set(f'Saved: {title}')
        messagebox.showinfo('Download finished', f'{title}\n\nSaved to {event.get("output_dir")}')
        self.url_var.set('')
        self.url_entry.focus_set()


def main() -> None:
    App().mainloop()


if __name__ == '__main__':
    main()
