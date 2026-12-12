#!/usr/bin/env python3
"""Minimal single-shot desktop GUI for downloader.py (Tkinter, stdlib only).

Run with:  python3 ui.py
Paste a URL, choose video or audio-only, press Download. A running download can
be cancelled, and the colour scheme (dark by default) is toggled in the top-right
corner.

`python3 ui.py --self-test` runs a headless check of the environment (used by the
Windows build in CI to verify the frozen executable).
"""

import queue
import sys
import threading
import traceback
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from downloader import DownloadCancelled, download, ffmpeg_available, find_ffmpeg

AUDIO_FORMATS = ['mp3', 'm4a', 'opus', 'wav', 'flac']

PALETTES = {
    'dark': {
        'bg': '#1e1f22',
        'panel': '#24262a',
        'fg': '#e6e6e8',
        'muted': '#9a9da5',
        'field': '#2b2d31',
        'field_active': '#35383d',
        'field_fg': '#eceef1',
        'border': '#3f434a',
        'accent': '#3d7bff',
        'accent_active': '#5a8fff',
        'accent_fg': '#ffffff',
        'trough': '#2b2d31',
        'bar': '#3d7bff',
        'selection': '#2f5cab',
        'success_fg': '#7ee787',
        'error_fg': '#ff7b72',
        'warn_fg': '#e3b341',
        'ind_bg': '#2b2d31',
        'ind_border': '#5a5f68',
    },
    'light': {
        'bg': '#f0f0f0',
        'panel': '#e4e4e4',
        'fg': '#1b1b1b',
        'muted': '#5c5c5c',
        'field': '#ffffff',
        'field_active': '#f6f6f6',
        'field_fg': '#1b1b1b',
        'border': '#b9b9b9',
        'accent': '#3b6ea5',
        'accent_active': '#4a81bd',
        'accent_fg': '#ffffff',
        'trough': '#d8d8d8',
        'bar': '#3b6ea5',
        'selection': '#3b6ea5',
        'success_fg': '#1a7f37',
        'error_fg': '#b3261e',
        'warn_fg': '#9a6700',
        'ind_bg': '#ffffff',
        'ind_border': '#8f8f8f',
    },
}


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


def _shorten(text: str, limit: int) -> str:
    """Trim a title/message so it cannot stretch the status line."""
    return text if len(text) <= limit else text[:limit - 1].rstrip() + '…'


def human_eta(seconds) -> str:
    if not seconds:
        return '--:--'
    minutes, secs = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f'{hours}:{minutes:02d}:{secs:02d}'
    return f'{minutes:02d}:{secs:02d}'


def _style_combobox_popdown(root: tk.Misc, combobox: ttk.Combobox, palette: dict) -> None:
    """The dropdown list is a plain Tk listbox that ttk never styles for us."""
    try:
        popdown = root.tk.call('ttk::combobox::PopdownWindow', str(combobox))
        root.tk.call(f'{popdown}.f.l', 'configure',
                     '-background', palette['field'],
                     '-foreground', palette['field_fg'],
                     '-selectbackground', palette['selection'],
                     '-selectforeground', '#ffffff',
                     '-borderwidth', '0')
    except tk.TclError:
        pass


def apply_theme(root: tk.Misc, style: ttk.Style, name: str, comboboxes=()) -> dict:
    """Recolour every ttk widget class for the given palette."""
    p = PALETTES[name]

    root.configure(bg=p['bg'])

    style.configure('.',
                    background=p['bg'], foreground=p['fg'],
                    fieldbackground=p['field'], bordercolor=p['border'],
                    troughcolor=p['trough'], focuscolor=p['bg'],
                    selectbackground=p['selection'], selectforeground='#ffffff')

    style.configure('TFrame', background=p['bg'])
    style.configure('TLabel', background=p['bg'], foreground=p['fg'])
    style.configure('Muted.TLabel', background=p['bg'], foreground=p['muted'])
    style.configure('Success.TLabel', background=p['bg'], foreground=p['success_fg'])
    style.configure('Error.TLabel', background=p['bg'], foreground=p['error_fg'])
    style.configure('Warn.TLabel', background=p['bg'], foreground=p['warn_fg'])

    # --- buttons
    style.configure('TButton',
                    background=p['field'], foreground=p['field_fg'],
                    bordercolor=p['border'], lightcolor=p['field'], darkcolor=p['field'],
                    relief='flat', padding=(12, 5))
    style.map('TButton',
              background=[('disabled', p['panel']), ('pressed', p['border']), ('active', p['field_active'])],
              foreground=[('disabled', p['muted'])],
              bordercolor=[('disabled', p['panel'])],
              lightcolor=[('pressed', p['border']), ('active', p['field_active'])],
              darkcolor=[('pressed', p['border']), ('active', p['field_active'])])

    style.configure('Accent.TButton',
                    background=p['accent'], foreground=p['accent_fg'],
                    bordercolor=p['accent'], lightcolor=p['accent'], darkcolor=p['accent'],
                    relief='flat', padding=(14, 5))
    style.map('Accent.TButton',
              background=[('disabled', p['field']), ('pressed', p['accent']), ('active', p['accent_active'])],
              foreground=[('disabled', p['muted'])],
              bordercolor=[('disabled', p['panel'])],
              lightcolor=[('disabled', p['panel']), ('active', p['accent_active'])],
              darkcolor=[('disabled', p['panel']), ('active', p['accent_active'])])

    # --- text fields
    style.configure('TEntry',
                    fieldbackground=p['field'], foreground=p['field_fg'],
                    insertcolor=p['field_fg'], bordercolor=p['border'],
                    lightcolor=p['border'], darkcolor=p['border'],
                    selectbackground=p['selection'], selectforeground='#ffffff',
                    padding=5)
    style.map('TEntry',
              fieldbackground=[('disabled', p['panel'])],
              foreground=[('disabled', p['muted'])],
              selectbackground=[('!disabled', p['selection'])],
              bordercolor=[('focus', p['accent'])],
              lightcolor=[('focus', p['accent'])],
              darkcolor=[('focus', p['accent'])])

    style.configure('TCombobox',
                    fieldbackground=p['field'], background=p['field'],
                    foreground=p['field_fg'], arrowcolor=p['fg'],
                    bordercolor=p['border'], lightcolor=p['border'], darkcolor=p['border'],
                    selectbackground=p['field'], selectforeground=p['field_fg'],
                    padding=5)
    style.map('TCombobox',
              fieldbackground=[('disabled', p['panel']), ('readonly', p['field'])],
              background=[('disabled', p['panel']), ('readonly', p['field']), ('active', p['field_active'])],
              foreground=[('disabled', p['muted']), ('readonly', p['field_fg'])],
              arrowcolor=[('disabled', p['muted'])],
              selectbackground=[('readonly', p['field'])],
              selectforeground=[('readonly', p['field_fg'])],
              bordercolor=[('focus', p['accent'])],
              lightcolor=[('focus', p['accent'])],
              darkcolor=[('focus', p['accent'])])

    # --- radio / check indicators
    # Tk 9's clam theme draws these with -indicatorbackground/-indicatorforeground
    # (the Tk 8.6 option -indicatorcolor no longer exists). Tk silently ignores
    # options an element doesn't know, so both spellings are set: Tk 9 uses the
    # first pair, Tk 8.6 (bundled with Python <= 3.13) falls back to the last one.
    for box_style in ('TRadiobutton', 'TCheckbutton'):
        style.configure(box_style,
                        background=p['bg'], foreground=p['fg'],
                        indicatorbackground=p['ind_bg'], indicatorforeground=p['accent'],
                        upperbordercolor=p['ind_border'], lowerbordercolor=p['ind_border'],
                        indicatorcolor=p['ind_bg'],
                        bordercolor=p['border'], lightcolor=p['border'], darkcolor=p['border'],
                        focuscolor=p['bg'], padding=3)
        style.map(box_style,
                  background=[('active', p['bg'])],
                  foreground=[('disabled', p['muted'])],
                  indicatorbackground=[('disabled', p['panel']), ('selected', p['accent'])],
                  indicatorforeground=[('disabled', p['muted']), ('selected', p['accent_fg'])],
                  upperbordercolor=[('disabled', p['panel']), ('selected', p['accent'])],
                  lowerbordercolor=[('disabled', p['panel']), ('selected', p['accent'])],
                  indicatorcolor=[('disabled', p['panel']), ('selected', p['accent'])])

    # --- widgets Tk's own dialogs are built from
    # On Linux the file chooser and message boxes are drawn by Tk itself (not
    # natively), and their file list reads its colours from the Treeview style.
    style.configure('Treeview',
                    background=p['field'], fieldbackground=p['field'],
                    foreground=p['field_fg'], bordercolor=p['border'])
    style.map('Treeview',
              background=[('selected', p['selection'])],
              foreground=[('selected', p['accent_fg'])])
    style.configure('TScrollbar',
                    background=p['field'], troughcolor=p['trough'], bordercolor=p['border'],
                    lightcolor=p['field'], darkcolor=p['field'], arrowcolor=p['fg'],
                    relief='flat')
    style.map('TScrollbar',
              background=[('active', p['field_active']), ('pressed', p['border'])],
              arrowcolor=[('disabled', p['muted'])])
    style.configure('TMenubutton',
                    background=p['field'], foreground=p['field_fg'],
                    bordercolor=p['border'], lightcolor=p['field'], darkcolor=p['field'],
                    arrowcolor=p['fg'], relief='flat', padding=(12, 5))
    style.map('TMenubutton',
              background=[('active', p['field_active']), ('pressed', p['border'])],
              foreground=[('disabled', p['muted'])],
              arrowcolor=[('disabled', p['muted'])])

    # The dialog toplevels and their drop-down menus are plain Tk widgets, whose
    # colours are only reachable through the option database.
    for dialog_class in ('TkFDialog', 'TkChooseDir'):
        root.option_add(f'*{dialog_class}.background', p['bg'])
        root.option_add(f'*{dialog_class}.foreground', p['fg'])
    for pattern, value in (
        ('*Menu.background', p['panel']),
        ('*Menu.foreground', p['fg']),
        ('*Menu.activeBackground', p['accent']),
        ('*Menu.activeForeground', p['accent_fg']),
        ('*Menu.selectColor', p['accent']),
        ('*Menu.activeBorderWidth', '0'),
    ):
        root.option_add(pattern, value)

    # --- progress bar
    style.configure('TProgressbar',
                    background=p['bar'], troughcolor=p['trough'], bordercolor=p['border'],
                    lightcolor=p['bar'], darkcolor=p['bar'],
                    thickness=14, troughrelief='flat', pbarrelief='flat')

    for combo in comboboxes:
        _style_combobox_popdown(root, combo, p)

    return p


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('yt-dlp downloader')
        self.minsize(620, 0)

        self._style = ttk.Style(self)
        self._style.theme_use('clam')

        self.events: queue.Queue = queue.Queue()
        self._worker: threading.Thread | None = None
        self._cancel_event = threading.Event()
        self._running = False
        self._status_style = 'Muted.TLabel'

        self._build_widgets()
        self._apply_theme()
        if not ffmpeg_available():
            self._set_status('Ready — ffmpeg not found: audio/merge will fail.', 'Warn.TLabel')
        self.after(100, self._poll_events)
        self.protocol('WM_DELETE_WINDOW', self._on_close)

    # ---------------------------------------------------------------- layout
    def _build_widgets(self) -> None:
        outer = ttk.Frame(self, padding=14)
        outer.grid(row=0, column=0, sticky='nsew')
        outer.columnconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)

        header = ttk.Frame(outer)
        header.grid(row=0, column=0, sticky='we')
        header.columnconfigure(0, weight=1)
        ttk.Label(header, text='Video URL').grid(row=0, column=0, sticky='w')
        self.dark_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(header, text='Dark mode', variable=self.dark_var,
                        command=self._apply_theme).grid(row=0, column=1, sticky='e')

        self.url_var = tk.StringVar()
        self.url_entry = ttk.Entry(outer, textvariable=self.url_var, width=60)
        self.url_entry.grid(row=1, column=0, sticky='we', pady=(2, 12))

        mode_frame = ttk.Frame(outer)
        mode_frame.grid(row=2, column=0, sticky='we', pady=(0, 12))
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
        out_frame.grid(row=4, column=0, sticky='we', pady=(2, 14))
        out_frame.columnconfigure(0, weight=1)
        self.out_var = tk.StringVar(value=default_output_dir())
        ttk.Entry(out_frame, textvariable=self.out_var).grid(row=0, column=0, sticky='we')
        ttk.Button(out_frame, text='Browse…', command=self._browse).grid(row=0, column=1, padx=(6, 0))

        action = ttk.Frame(outer)
        action.grid(row=5, column=0, sticky='we')
        action.columnconfigure(2, weight=1)
        self.download_btn = ttk.Button(action, text='Download', style='Accent.TButton',
                                       command=self._start)
        self.download_btn.grid(row=0, column=0, padx=(0, 8))
        self.cancel_btn = ttk.Button(action, text='Cancel', command=self._cancel,
                                     state='disabled')
        self.cancel_btn.grid(row=0, column=1, padx=(0, 12))
        self.progress = ttk.Progressbar(action, mode='determinate', maximum=100)
        self.progress.grid(row=0, column=2, sticky='we')

        self.status = tk.StringVar(value='Ready.')
        # width=1 keeps the status text from ever resizing the window: the label is
        # stretched by the grid and clips long text instead.
        self.status_label = ttk.Label(outer, textvariable=self.status, style='Muted.TLabel',
                                      anchor='w', width=1)
        self.status_label.grid(row=6, column=0, sticky='we', pady=(12, 0))

        self.url_entry.focus_set()
        self.bind('<Return>', lambda _event: self._start())
        self.bind('<Escape>', lambda _event: self._cancel())

    def _apply_theme(self) -> None:
        apply_theme(self, self._style, 'dark' if self.dark_var.get() else 'light',
                    comboboxes=(self.format_box,))
        self.status_label.configure(style=self._status_style)
        # The dropdown listbox is created lazily by Tk; refresh it once it exists
        # so a live theme switch doesn't leave a light dropdown behind.
        self.after(300, lambda: _style_combobox_popdown(
            self, self.format_box, PALETTES['dark' if self.dark_var.get() else 'light']))

    def _set_status(self, text: str, style: str = 'Muted.TLabel') -> None:
        self.status.set(text)
        if style != self._status_style:
            self.status_label.configure(style=style)
            self._status_style = style

    def _sync_format(self) -> None:
        state = 'readonly' if self.mode.get() == 'audio' else 'disabled'
        self.format_box.configure(state=state)

    def _browse(self) -> None:
        chosen = filedialog.askdirectory(initialdir=self.out_var.get() or str(Path.cwd()))
        if chosen:
            self.out_var.set(chosen)

    # --------------------------------------------------------------- actions
    def _start(self) -> None:
        if self._running:
            return
        url = self.url_var.get().strip()
        if not url:
            messagebox.showwarning('Missing URL', 'Paste a video URL first.')
            return

        outdir = self.out_var.get().strip() or '.'
        audio_only = self.mode.get() == 'audio'
        audio_format = self.format_var.get()

        self._cancel_event.clear()
        self._running = True
        self.download_btn.configure(state='disabled')
        self.cancel_btn.configure(state='normal')
        self.progress.configure(value=0)
        self._set_status('Starting…')

        self._worker = threading.Thread(
            target=self._run_download,
            args=(url, outdir, audio_only, audio_format),
            daemon=True,
        )
        self._worker.start()

    def _cancel(self) -> None:
        if not self._running:
            return
        self._cancel_event.set()
        self.cancel_btn.configure(state='disabled')
        self._set_status('Cancelling…')

    def _run_download(self, url: str, outdir: str, audio_only: bool, audio_format: str) -> None:
        """Worker thread: never touch widgets here, only post events."""
        try:
            info = download(url, output_dir=outdir, audio_only=audio_only,
                            audio_format=audio_format,
                            progress_callback=self.events.put, quiet=True,
                            should_cancel=self._cancel_event.is_set)
        except DownloadCancelled:
            self.events.put({'status': 'cancelled'})
            return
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
            if event.get('status') in ('done', 'error', 'cancelled'):
                self._finish(event)
                latest = None
            else:
                latest = event
        if latest is not None and self._running:
            self._show_progress(latest)
        self.after(100, self._poll_events)

    def _show_progress(self, event: dict) -> None:
        if event.get('status') in ('finished', 'converting'):
            self.progress.configure(value=100)
            self._set_status('Download complete, finalising…' if event['status'] == 'finished'
                             else 'Converting audio…')
            return

        percent = event.get('percent')
        downloaded = human_bytes(event.get('downloaded_bytes'))
        if percent is None:
            # Total size unknown until yt-dlp reports it.
            self._set_status(f'Downloading… {downloaded}')
            return

        self.progress.configure(value=percent)
        total = human_bytes(event.get('total_bytes'))
        speed = event.get('speed')
        speed_text = f'{human_bytes(speed)}/s' if speed else '—'
        self._set_status(
            f'Downloading {percent:5.1f}%   {downloaded} / {total}   '
            f'{speed_text}   ETA {human_eta(event.get("eta"))}'
        )

    def _finish(self, event: dict) -> None:
        self._running = False
        self.download_btn.configure(state='normal')
        self.cancel_btn.configure(state='disabled')
        status = event.get('status')

        if status == 'cancelled':
            self.progress.configure(value=0)
            self._set_status('Cancelled.')
            return

        if status == 'error':
            self.progress.configure(value=0)
            message = event.get('message') or 'unknown error'
            self._set_status(f'Failed: {_shorten(message, 46)}', 'Error.TLabel')
            messagebox.showerror('Download failed', message)
            return

        self.progress.configure(value=100)
        title = event.get('title') or 'unknown title'
        self._set_status(f'Saved: {_shorten(title, 46)}', 'Success.TLabel')
        messagebox.showinfo('Download finished', f'{title}\n\nSaved to {event.get("output_dir")}')
        self.url_var.set('')
        self.url_entry.focus_set()

    def _on_close(self) -> None:
        if self._running:
            self._cancel_event.set()
        self.destroy()


def _say(message: str) -> None:
    """Print when a console exists; a --windowed build has sys.stdout = None."""
    if sys.stdout is not None:
        print(message, flush=True)


def self_test() -> int:
    """Headless sanity check of the runtime, used by the CI build of the .exe.

    Writes a report to self-test-report.txt: a --windowed build has no console,
    so the exit code alone would not say what failed.
    """
    lines: list[str] = []
    problems: list[str] = []

    def note(message: str) -> None:
        lines.append(message)

    note(f'frozen: {getattr(sys, "frozen", False)} | executable: {sys.executable}')

    try:
        import yt_dlp
        # Importing the extractor package pulls in every site extractor, which is
        # the part a frozen build most easily loses.
        from yt_dlp.extractor import gen_extractor_classes
        note(f'yt-dlp {yt_dlp.version.__version__}, {len(list(gen_extractor_classes()))} extractors')
    except Exception:
        problems.append(f'yt_dlp import failed:\n{traceback.format_exc()}')

    try:
        note(f'Tk {tk.TkVersion}')
        root = tk.Tk()
        root.withdraw()
        root.update_idletasks()
        root.destroy()
        note('Tk window created and destroyed')
    except Exception:
        problems.append(f'tkinter/Tk failed:\n{traceback.format_exc()}')

    try:
        if ffmpeg_available():
            note(f'ffmpeg: {find_ffmpeg() or "found on PATH"}')
        else:
            problems.append('ffmpeg not found')
    except Exception:
        problems.append(f'ffmpeg check failed:\n{traceback.format_exc()}')

    for problem in problems:
        note(f'FAIL: {problem}')
    note('self-test: ' + ('FAILED' if problems else 'ok'))

    report = '\n'.join(lines) + '\n'
    _say(report)
    try:
        Path('self-test-report.txt').write_text(report, encoding='utf-8')
    except OSError:
        pass
    return 1 if problems else 0


def main() -> None:
    if '--self-test' in sys.argv[1:]:
        raise SystemExit(self_test())
    App().mainloop()


if __name__ == '__main__':
    main()
