#!/usr/bin/env python3
"""
SSH Remote Connection Tool — GUI client built with tkinter + paramiko.

Features
--------
- Dark modern theme (Catppuccin Mocha inspired)
- Interactive SSH shell with ANSI colour / style / 256-colour rendering
- Multi-tab sessions with close buttons
- Password or private-key authentication
- Connection profile save / load (JSON)
- SFTP file browser with upload / download
- Scrollback buffer, font zoom, terminal resize notification
- Welcome screen with quick-connect

Dependencies: paramiko   (pip install paramiko)
"""

from __future__ import annotations

import json
import os
import queue
import re
import stat
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from i18n import _, set_language, get_language

# ── dependency check ─────────────────────────────────────────────────────────
try:
    import paramiko
    from paramiko.ssh_exception import (
        AuthenticationException,
        BadHostKeyException,
        SSHException,
    )
except ImportError:
    sys.exit(
        "paramiko is required but not installed.\n"
        "Install with:  pip install paramiko"
    )

# ═══════════════════════════════════════════════════════════════════════════════
# Theme & Constants
# ═══════════════════════════════════════════════════════════════════════════════

# ── palette: Catppuccin Mocha inspired ──
C = {
    "bg":      "#1e1e2e",
    "surface": "#313244",
    "overlay": "#45475a",
    "border":  "#585b70",
    "fg":      "#cdd6f4",
    "subtext": "#a6adc8",
    "accent":  "#89b4fa",
    "green":   "#a6e3a1",
    "red":     "#f38ba8",
    "yellow":  "#f9e2af",
    "mauve":   "#cba6f7",
    "teal":    "#94e2d5",
    "crust":   "#11111b",
    "text_bg": "#181825",
}

CONFIG_FILE = Path.home() / ".ssh_gui_profiles.json"
MAX_SCROLLBACK_LINES = 10_000
READ_CHUNK_SIZE = 4096
RECONNECT_DELAY_MS = 50
DEFAULT_PORT = 22
FONT_FAMILY = "Consolas"

# base font size — zoom changes this
_BASE_SIZE = 11
_current_size = _BASE_SIZE

def _font(size: int | None = None, bold: bool = False, italic: bool = False) -> tuple:
    s = size if size is not None else _current_size
    if bold:
        return (FONT_FAMILY, s, "bold")
    if italic:
        return (FONT_FAMILY, s, "italic")
    return (FONT_FAMILY, s)

# ── ANSI colour palette (0-15) ───────────────────────────────────────────────
ANSI_PALETTE: dict[int, str] = {
    0:  C["crust"],   1:  C["red"],    2:  C["green"],   3:  C["yellow"],
    4:  C["accent"],  5:  C["mauve"],  6:  C["teal"],    7:  C["fg"],
    8:  "#585b70",    9:  "#f38ba8",  10:  "#a6e3a1",  11:  "#f9e2af",
    12: "#89b4fa",   13:  "#cba6f7",  14:  "#94e2d5",  15:  "#ffffff",
}

# ── helpers ──────────────────────────────────────────────────────────────────

def _hex_from_256(code: int) -> str:
    if code < 16:
        return ANSI_PALETTE.get(code, C["fg"])
    if 16 <= code <= 231:
        code -= 16
        r = (code // 36) * 40 + (55 if code // 36 > 0 else 0)
        g = ((code % 36) // 6) * 40 + (55 if ((code % 36) // 6) > 0 else 0)
        b = (code % 6) * 40 + (55 if (code % 6) > 0 else 0)
        return f"#{r:02x}{g:02x}{b:02x}"
    grey = (code - 232) * 10 + 8
    return f"#{grey:02x}{grey:02x}{grey:02x}"


def _apply_theme(root: tk.Tk) -> None:
    """Configure ttk styles and root window appearance."""
    root.configure(bg=C["bg"])
    style = ttk.Style(root)
    style.theme_use("clam")

    # ── general defaults ──
    style.configure(".", background=C["bg"], foreground=C["fg"],
                    fieldbackground=C["surface"], borderwidth=0,
                    font=_font(), troughcolor=C["crust"])

    # ── TFrame ──
    style.configure("TFrame", background=C["bg"])
    style.configure("Surface.TFrame", background=C["surface"])
    style.configure("Toolbar.TFrame", background=C["crust"])

    # ── TLabel ──
    style.configure("TLabel", background=C["bg"], foreground=C["subtext"], font=_font())
    style.configure("Accent.TLabel", foreground=C["accent"])
    style.configure("Green.TLabel", foreground=C["green"])
    style.configure("Red.TLabel", foreground=C["red"])
    style.configure("Title.TLabel", font=_font(size=18, bold=True), foreground=C["fg"])
    style.configure("Heading.TLabel", font=_font(size=12, bold=True), foreground=C["fg"])
    style.configure("StatusBar.TLabel", background=C["crust"], foreground=C["subtext"],
                    font=_font(size=9), padding=(8, 3))

    # ── TButton ──
    style.configure("TButton",
                    background=C["surface"], foreground=C["fg"],
                    borderwidth=1, relief=tk.FLAT, padding=(14, 5),
                    font=_font())
    style.map("TButton",
              background=[("active", C["overlay"]), ("pressed", C["accent"])],
              foreground=[("active", C["fg"])])
    style.configure("Accent.TButton",
                    background=C["accent"], foreground=C["crust"],
                    font=_font(bold=True), padding=(16, 6))
    style.map("Accent.TButton",
              background=[("active", "#b4d0fb"), ("pressed", "#74a8f7")])
    style.configure("Danger.TButton",
                    background=C["red"], foreground=C["crust"],
                    font=_font(bold=True), padding=(16, 6))
    style.configure("Small.TButton", padding=(8, 2), font=_font(size=9))
    style.configure("Icon.TButton", padding=(2, 0), font=_font(size=10, bold=True))

    # ── TEntry ──
    style.configure("TEntry",
                    fieldbackground=C["surface"], foreground=C["fg"],
                    insertcolor=C["fg"], borderwidth=1, padding=(8, 5),
                    relief=tk.FLAT, font=_font())
    style.map("TEntry",
              fieldbackground=[("focus", C["text_bg"])],
              bordercolor=[("focus", C["accent"])])

    # ── TNotebook / tabs ──
    style.configure("TNotebook", background=C["bg"], borderwidth=0, tabmargins=[0, 0, 0, 0])
    style.configure("TNotebook.Tab",
                    background=C["surface"], foreground=C["subtext"],
                    padding=(16, 6), font=_font(), borderwidth=0)
    style.map("TNotebook.Tab",
              background=[("selected", C["bg"]), ("active", C["overlay"])],
              foreground=[("selected", C["fg"]), ("active", C["fg"])],
              expand=[("selected", [0, 0, 0, 0])])

    # ── Treeview ──
    style.configure("Treeview",
                    background=C["surface"], foreground=C["fg"],
                    fieldbackground=C["surface"], borderwidth=0,
                    font=_font(), rowheight=26)
    style.configure("Treeview.Heading",
                    background=C["overlay"], foreground=C["fg"],
                    font=_font(bold=True), borderwidth=0, padding=(8, 4))
    style.map("Treeview",
              background=[("selected", C["accent"])],
              foreground=[("selected", C["crust"])])

    # ── PanedWindow ──
    style.configure("TPanedwindow", background=C["border"])

    # ── Scrollbar ──
    style.configure("Vertical.TScrollbar",
                    background=C["surface"], troughcolor=C["crust"],
                    borderwidth=0, arrowsize=0, gripcount=0)
    style.map("Vertical.TScrollbar",
              background=[("active", C["overlay"]), ("pressed", C["accent"])])
    style.configure("Horizontal.TScrollbar",
                    background=C["surface"], troughcolor=C["crust"],
                    borderwidth=0, arrowsize=0, gripcount=0)
    style.map("Horizontal.TScrollbar",
              background=[("active", C["overlay"]), ("pressed", C["accent"])])

    # ── Radiobutton ──
    style.configure("TRadiobutton",
                    background=C["bg"], foreground=C["fg"],
                    font=_font(), indicatorcolor=C["overlay"])
    style.map("TRadiobutton",
              indicatorcolor=[("selected", C["accent"])])

    # ── Separator ──
    style.configure("TSeparator", background=C["border"])

    # ── Notebook tab list ──
    style.layout("TNotebook.Tab", [
        ("Notebook.tab", {"sticky": "nswe", "children": [
            ("Notebook.padding", {"side": "top", "sticky": "nswe", "children": [
                ("Notebook.label", {"side": "left", "sticky": ""}),
            ]}),
        ]}),
    ])

    root.option_add("*Font", _font())


# ═══════════════════════════════════════════════════════════════════════════════
# Profile persistence
# ═══════════════════════════════════════════════════════════════════════════════

def load_profiles() -> list[dict]:
    if CONFIG_FILE.is_file():
        try:
            return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except Exception:
            return []
    return []


def save_profile(profile: dict) -> None:
    profiles = load_profiles()
    name = profile.get("name", "")
    for i, p in enumerate(profiles):
        if p.get("name") == name:
            profiles[i] = profile
            break
    else:
        profiles.append(profile)
    CONFIG_FILE.write_text(json.dumps(profiles, indent=2, ensure_ascii=False), encoding="utf-8")


def delete_profile(name: str) -> None:
    profiles = [p for p in load_profiles() if p.get("name") != name]
    CONFIG_FILE.write_text(json.dumps(profiles, indent=2, ensure_ascii=False), encoding="utf-8")


# ═══════════════════════════════════════════════════════════════════════════════
# Welcome Screen
# ═══════════════════════════════════════════════════════════════════════════════

class WelcomeFrame(ttk.Frame):
    """Shown when no sessions are open."""

    def __init__(self, parent: tk.Widget, app: "SSHGUI"):
        super().__init__(parent, style="TFrame")
        self._app = app

        # center container
        inner = ttk.Frame(self, style="TFrame")
        inner.place(relx=0.5, rely=0.4, anchor=tk.CENTER)

        # title
        ttk.Label(inner, text=_("SSH Remote Connection Tool"),
                  style="Title.TLabel").pack(pady=(0, 4))
        ttk.Label(inner, text=_("Secure shell client with multi-tab sessions"),
                  style="TLabel", font=_font(size=10)).pack(pady=(0, 20))

        # quick-connect row
        row = ttk.Frame(inner, style="TFrame")
        row.pack(pady=(0, 6))
        self._quick_entry = ttk.Entry(row, width=36, font=_font(size=12))
        self._quick_entry.pack(side=tk.LEFT, padx=(0, 8))
        self._quick_entry.insert(0, _("user@host"))
        self._quick_entry.bind("<FocusIn>", lambda e: self._on_focus_in())
        self._quick_entry.bind("<FocusOut>", lambda e: self._on_focus_out())
        self._quick_entry.bind("<Return>", lambda e: self._quick_connect())
        ttk.Button(row, text=_("Quick Connect"), style="Accent.TButton",
                   command=self._quick_connect).pack(side=tk.LEFT)

        ttk.Label(inner, text=_("or"), style="TLabel",
                  font=_font(size=9)).pack(pady=(6, 4))

        # action buttons
        ttk.Button(inner, text=_("+  New Connection"), style="TButton",
                   command=self._new_conn).pack(pady=3)
        ttk.Button(inner, text=_("📁  Saved Profiles"), style="TButton",
                   command=self._app._manage_profiles).pack(pady=3)

        # recent profiles
        profiles = load_profiles()
        if profiles:
            ttk.Separator(inner, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=(12, 8))
            ttk.Label(inner, text=_("Recent Profiles"), style="Heading.TLabel").pack(pady=(0, 6))
            for p in profiles[:5]:
                name = p.get("name", f"{p['username']}@{p['host']}")
                btn = ttk.Button(inner,
                                 text=f"  {name}",
                                 style="TButton",
                                 command=lambda pp=p: self._app._open_session(pp.copy()))
                btn.pack(fill=tk.X, pady=1)

        ttk.Separator(inner, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=(12, 8))
        ttk.Label(inner, text=_("Ctrl+N  New  •  Ctrl+W  Close tab  •  Ctrl+Scroll  Zoom"),
                  style="TLabel", font=_font(size=8)).pack()

    def _on_focus_in(self) -> None:
        if self._quick_entry.get() == "user@host":
            self._quick_entry.delete(0, tk.END)

    def _on_focus_out(self) -> None:
        if not self._quick_entry.get().strip():
            self._quick_entry.insert(0, "user@host")

    def _quick_connect(self) -> None:
        conn_str = self._quick_entry.get().strip()
        if conn_str and conn_str != "user@host":
            self._app._quick_connect(conn_str)

    def _new_conn(self) -> None:
        self._app._new_connection()


# ═══════════════════════════════════════════════════════════════════════════════
# ANSI Terminal Widget
# ═══════════════════════════════════════════════════════════════════════════════

class AnsiTerminal(tk.Frame):
    """Dark-themed terminal widget with ANSI / 256-colour / true-colour support."""

    def __init__(self, parent: tk.Widget, **kw):
        super().__init__(parent, bg=C["bg"], **kw)

        self.scrollbar = ttk.Scrollbar(self, orient=tk.VERTICAL)
        self.text = tk.Text(
            self,
            wrap=tk.CHAR,
            state=tk.DISABLED,
            bg=C["text_bg"],
            fg=C["fg"],
            insertbackground=C["fg"],
            selectbackground=C["accent"],
            selectforeground=C["crust"],
            font=_font(),
            yscrollcommand=self._on_scroll,
            relief=tk.FLAT,
            borderwidth=0,
            highlightthickness=0,
            padx=6, pady=4,
        )
        self.scrollbar.config(command=self.text.yview)
        self.scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # tags
        for idx, hexc in ANSI_PALETTE.items():
            self.text.tag_config(f"fg_{idx}", foreground=hexc)
            self.text.tag_config(f"bg_{idx}", background=hexc)
        self.text.tag_config("bold",      font=_font(bold=True))
        self.text.tag_config("dim",       foreground=C["subtext"])
        self.text.tag_config("italic",    font=_font(italic=True))
        self.text.tag_config("underline", font=_font(), underline=True)
        self.text.tag_config("blink",     foreground=C["fg"], background=C["overlay"])
        self.text.tag_config("reverse",   foreground=C["text_bg"], background=C["fg"])
        self.text.tag_config("hidden",    foreground=C["text_bg"])

        # parser state
        self._state: int = 0
        self._params: str = ""
        self._osc_str: str = ""
        self._line_buf: list[str] = []
        self._active_sgr: dict[str, bool] = {
            "bold": False, "dim": False, "italic": False, "underline": False,
            "blink": False, "reverse": False, "hidden": False,
        }
        self._fg_ext: str | None = None
        self._bg_ext: str | None = None
        self._csi_ext: int = 0
        self._csi_ext_rgb: list[int] = []
        self._ext_tag_cache: dict[str, bool] = {}
        self._fg: int = 7
        self._bg: int = -1

    # ── public ──────────────────────────────────────────────────────────────

    def feed(self, data: str | bytes) -> None:
        if isinstance(data, bytes):
            data = data.decode("utf-8", errors="replace")
        self.text.after(0, self._feed_gui, data)

    def clear(self) -> None:
        self.text.after(0, self._clear_gui)

    def write_line(self, text: str, tag: str | None = None) -> None:
        self.text.after(0, self._write_line_gui, text, tag)

    @property
    def current_font_size(self) -> int:
        return _current_size

    def setup_context_menu(self) -> None:
        menu = tk.Menu(self.text, tearoff=0,
                       bg=C["surface"], fg=C["fg"],
                       activebackground=C["accent"], activeforeground=C["crust"],
                       font=_font(size=10))
        menu.add_command(label=_("Copy"), command=self._copy_selection)
        menu.add_command(label=_("Select All"), command=self._select_all)
        self.text.bind("<Button-3>", lambda e: menu.tk_popup(e.x_root, e.y_root))
        self.text.bind("<Control-Shift-C>", lambda e: self._copy_selection())

    def zoom_in(self) -> None:
        self._zoom(1)

    def zoom_out(self) -> None:
        self._zoom(-1)

    def _zoom(self, delta: int) -> None:
        global _current_size
        _current_size = max(7, min(28, _current_size + delta))
        new_font = _font()
        self.text.config(font=new_font)
        self.text.tag_config("bold", font=_font(bold=True))
        self.text.tag_config("italic", font=_font(italic=True))
        self.text.tag_config("underline", font=_font(), underline=True)

    def dimensions(self) -> tuple[int, int]:
        f = tkfont.Font(font=_font())
        char_w = f.measure("X")
        char_h = f.metrics("linespace")
        w = self.text.winfo_width() - 12  # padx
        h = self.text.winfo_height() - 8  # pady
        cols = max(20, w // char_w) if char_w > 0 else 80
        rows = max(4, h // char_h) if char_h > 0 else 24
        return cols, rows

    # ── copy ───────────────────────────────────────────────────────────────

    def _copy_selection(self) -> None:
        try:
            sel = self.text.get(tk.SEL_FIRST, tk.SEL_LAST)
            self.text.clipboard_clear()
            self.text.clipboard_append(sel)
        except tk.TclError:
            pass

    def _select_all(self) -> None:
        self.text.tag_add(tk.SEL, "1.0", tk.END)

    # ── GUI helpers ────────────────────────────────────────────────────────

    def _clear_gui(self) -> None:
        self.text.config(state=tk.NORMAL)
        self.text.delete("1.0", tk.END)
        self.text.config(state=tk.DISABLED)

    def _write_line_gui(self, text: str, tag: str | None = None) -> None:
        self.text.config(state=tk.NORMAL)
        self.text.insert(tk.END, text + "\n", tag)
        self.text.see(tk.END)
        self._trim_scrollback()
        self.text.config(state=tk.DISABLED)

    def _feed_gui(self, data: str) -> None:
        self.text.config(state=tk.NORMAL)
        for ch in data:
            self._handle_char(ch)
        self._flush_inline()
        self.text.see(tk.END)
        self._trim_scrollback()
        self.text.config(state=tk.DISABLED)

    # ── ANSI state machine ─────────────────────────────────────────────────

    def _handle_char(self, ch: str) -> None:
        if self._state == 0:
            if ch == "\x1b":
                self._state = 1
            elif ch == "\r":
                pass
            elif ch == "\n":
                self._text_insert("\n")
            elif ch == "\b":
                if self._line_buf:
                    self._line_buf.pop()
            elif ch == "\x07":
                pass
            else:
                self._line_buf.append(ch)
        elif self._state == 1:
            if ch == "[":
                self._state = 2
                self._params = ""
            elif ch == "]":
                self._state = 3
                self._osc_str = ""
            elif ch == "c":
                self._sgr_reset()
                self._clear_gui()
                self._state = 0
            else:
                self._state = 0
        elif self._state == 2:
            if ch.isalpha() or ch in ("~",):
                self._handle_csi(ch)
                self._state = 0
            else:
                self._params += ch
        elif self._state == 3:
            if ch == "\x07" or (self._osc_str.endswith("\x1b") and ch == "\\"):
                self._state = 0
            else:
                self._osc_str += ch

    def _handle_csi(self, final: str) -> None:
        # Extract DEC private prefix (? / > / !) and strip nested ESC garbage
        params_str = self._params
        prefix = ""
        if params_str and params_str[0] in "?>!":
            prefix = params_str[0]
            params_str = params_str[1:]
        if "\x1b" in params_str:
            params_str = params_str.split("\x1b")[0]
        try:
            nums = [int(x) if x else 0 for x in params_str.split(";")]
        except ValueError:
            nums = []
        if final == "m":
            if not nums:
                nums = [0]
            for n in nums:
                self._apply_sgr(n)
            self._csi_ext = 0
        elif final == "A":
            self._flush_inline()
            self._cursor_up(nums[0] or 1)
        elif final == "B":
            self._flush_inline()
            self._cursor_down(nums[0] or 1)
        elif final == "C":
            self._line_buf.extend([" "] * (nums[0] or 1))
        elif final == "D":
            self._flush_inline()
            n = nums[0] or 1
            self._line_buf = self._line_buf[:-n] if n <= len(self._line_buf) else []
        elif final in ("H", "f"):
            self._set_cursor_row(max(1, nums[0] or 1))
        elif final == "J":
            self._flush_inline()
            n = nums[0] if nums else 0
            if n == 2:
                self._clear_gui()
            elif n in (0, 1):
                self._erase_from_cursor(n == 1)
        elif final == "K":
            n = nums[0] if nums else 0
            if n == 2:
                self._line_buf.clear()
            elif n == 1:
                self._line_buf.clear()
        elif final == "r":
            pass
        elif final == "h" and prefix == "?":
            pass  # DEC private mode set — ignore
        elif final == "l" and prefix == "?":
            pass  # DEC private mode reset — ignore

    # ── SGR ────────────────────────────────────────────────────────────────

    def _apply_sgr(self, code: int) -> None:
        if self._csi_ext in (38, 48):
            if code == 5:
                return
            if code == 2:
                self._csi_ext_rgb = []
                return
            if self._csi_ext_rgb is not None:
                self._csi_ext_rgb.append(code)
                if len(self._csi_ext_rgb) == 3:
                    r, g, b = self._csi_ext_rgb
                    hexc = f"#{r:02x}{g:02x}{b:02x}"
                    if self._csi_ext == 38:
                        self._fg_ext = hexc
                    else:
                        self._bg_ext = hexc
                    self._csi_ext_rgb = []
                    self._csi_ext = 0
                return
            if code < 256:
                hexc = _hex_from_256(code)
                if self._csi_ext == 38:
                    self._fg_ext = hexc
                else:
                    self._bg_ext = hexc
                self._csi_ext = 0
                return

        if code == 0:
            self._sgr_reset()
        elif code == 1:
            self._active_sgr["bold"] = True
        elif code == 2:
            self._active_sgr["dim"] = True
        elif code == 3:
            self._active_sgr["italic"] = True
        elif code == 4:
            self._active_sgr["underline"] = True
        elif code == 5:
            self._active_sgr["blink"] = True
        elif code == 7:
            self._active_sgr["reverse"] = True
        elif code == 8:
            self._active_sgr["hidden"] = True
        elif code == 22:
            self._active_sgr["bold"] = False
            self._active_sgr["dim"] = False
        elif code == 23:
            self._active_sgr["italic"] = False
        elif code == 24:
            self._active_sgr["underline"] = False
        elif code == 25:
            self._active_sgr["blink"] = False
        elif code == 27:
            self._active_sgr["reverse"] = False
        elif code == 28:
            self._active_sgr["hidden"] = False
        elif 30 <= code <= 37:
            self._fg = code - 30
            self._fg_ext = None
        elif code == 38:
            self._csi_ext = 38
        elif code == 39:
            self._fg = 7
            self._fg_ext = None
        elif 40 <= code <= 47:
            self._bg = code - 40
            self._bg_ext = None
        elif code == 48:
            self._csi_ext = 48
        elif code == 49:
            self._bg = -1
            self._bg_ext = None
        elif 90 <= code <= 97:
            self._fg = code - 90 + 8
        elif 100 <= code <= 107:
            self._bg = code - 100 + 8

    def _sgr_reset(self) -> None:
        for k in self._active_sgr:
            self._active_sgr[k] = False
        self._fg_ext = None
        self._bg_ext = None
        self._csi_ext = 0
        self._csi_ext_rgb = []
        self._fg = 7
        self._bg = -1

    # ── text insert ────────────────────────────────────────────────────────

    def _text_insert(self, text: str) -> None:
        if not text:
            return
        start = self.text.index(tk.END + "-1c")
        self.text.insert(tk.END, text)
        end = self.text.index(tk.END + "-1c")
        self._apply_tags(start, end)

    def _apply_tags(self, start: str, end: str) -> None:
        if self._fg_ext:
            self._ensure_ext_tag("fg", self._fg_ext, foreground=self._fg_ext)
            self.text.tag_add(self._ext_tag_key("fg", self._fg_ext), start, end)
        elif self._fg >= 0:
            self.text.tag_add(f"fg_{self._fg}", start, end)
        if self._bg_ext:
            self._ensure_ext_tag("bg", self._bg_ext, background=self._bg_ext)
            self.text.tag_add(self._ext_tag_key("bg", self._bg_ext), start, end)
        elif self._bg >= 0:
            self.text.tag_add(f"bg_{self._bg}", start, end)
        for name, active in self._active_sgr.items():
            if active:
                self.text.tag_add(name, start, end)

    @staticmethod
    def _ext_tag_key(prefix: str, colour: str) -> str:
        return f"{prefix}_{colour.replace('#', 'x')}"

    def _ensure_ext_tag(self, prefix: str, colour: str, **kw) -> None:
        key = self._ext_tag_key(prefix, colour)
        if key not in self._ext_tag_cache:
            self.text.tag_config(key, **kw)
            self._ext_tag_cache[key] = True

    def _flush_inline(self) -> None:
        if self._line_buf:
            self._text_insert("".join(self._line_buf))
            self._line_buf.clear()

    # ── cursor / screen ────────────────────────────────────────────────────

    def _cursor_up(self, n: int) -> None:
        current = self.text.index(tk.INSERT)
        row = int(current.split(".")[0])
        self.text.mark_set(tk.INSERT, f"{max(1, row - n)}.0")

    def _cursor_down(self, n: int) -> None:
        current = self.text.index(tk.INSERT)
        row = int(current.split(".")[0])
        last = int(self.text.index(tk.END).split(".")[0])
        self.text.mark_set(tk.INSERT, f"{min(last, row + n)}.0")

    def _set_cursor_row(self, row: int) -> None:
        self.text.mark_set(tk.INSERT, f"{row}.0")

    def _erase_from_cursor(self, to_beginning: bool) -> None:
        cursor = self.text.index(tk.INSERT)
        if to_beginning:
            self.text.delete("1.0", cursor)
        else:
            self.text.delete(cursor, tk.END)

    def _trim_scrollback(self) -> None:
        lines = int(self.text.index(tk.END).split(".")[0])
        if lines > MAX_SCROLLBACK_LINES:
            extra = lines - MAX_SCROLLBACK_LINES
            self.text.delete("1.0", f"{extra + 1}.0")

    def _on_scroll(self, *args) -> None:
        self.scrollbar.set(*args)


# ═══════════════════════════════════════════════════════════════════════════════
# SFTP Browser
# ═══════════════════════════════════════════════════════════════════════════════

class SFTPBrowser(ttk.Frame):
    """Styled remote-filesystem browser."""

    def __init__(self, parent: tk.Widget, on_status: callable, **kw):
        super().__init__(parent, style="Surface.TFrame", **kw)
        self._sftp: paramiko.SFTPClient | None = None
        self._on_status = on_status
        self._cwd = "/"

        # header
        header = ttk.Frame(self, style="Surface.TFrame")
        header.pack(fill=tk.X, padx=8, pady=(8, 4))
        ttk.Label(header, text="📂 SFTP Browser", style="Heading.TLabel").pack(side=tk.LEFT)

        # path bar
        path_bar = ttk.Frame(self, style="Surface.TFrame")
        path_bar.pack(fill=tk.X, padx=8, pady=(0, 4))
        self._path_var = tk.StringVar(value=self._cwd)
        ttk.Entry(path_bar, textvariable=self._path_var, font=_font(size=10)).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
        ttk.Button(path_bar, text=_("Go"), style="Small.TButton",
                   command=self._navigate).pack(side=tk.LEFT, padx=2)
        ttk.Button(path_bar, text="⬇", style="Small.TButton",
                   command=self._download).pack(side=tk.LEFT, padx=2)
        ttk.Button(path_bar, text="⬆", style="Small.TButton",
                   command=self._upload).pack(side=tk.LEFT, padx=2)

        # tree
        columns = ("name", "size", "type", "mtime")
        self.tree = ttk.Treeview(
            self, columns=columns, show="headings", selectmode=tk.BROWSE)
        self.tree.heading("name",  text=_("Name"),     anchor=tk.W)
        self.tree.heading("size",  text=_("Size"),     anchor=tk.E)
        self.tree.heading("type",  text=_("Type"),     anchor=tk.W)
        self.tree.heading("mtime", text=_("Modified"), anchor=tk.W)
        self.tree.column("name",  width=200, stretch=True)
        self.tree.column("size",  width=80,  stretch=False)
        self.tree.column("type",  width=50,  stretch=False)
        self.tree.column("mtime", width=140, stretch=False)
        self.tree.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))
        self.tree.bind("<Double-1>", lambda e: self._navigate())

    def set_sftp(self, sftp: paramiko.SFTPClient | None) -> None:
        self._sftp = sftp
        self._cwd = "/"
        if sftp:
            try:
                self._cwd = sftp.getcwd() or "/"
            except Exception:
                self._cwd = "/"
            self.refresh()

    def refresh(self) -> None:
        if not self._sftp:
            return
        self.tree.delete(*self.tree.get_children())
        self._path_var.set(self._cwd)
        try:
            for entry in sorted(
                self._sftp.listdir_attr(self._cwd),
                key=lambda a: (not stat.S_ISDIR(a.st_mode), a.filename.lower()),
            ):
                mode = entry.st_mode
                ftype = "📁" if stat.S_ISDIR(mode) else "📄"
                size = "" if stat.S_ISDIR(mode) else self._fmt_size(entry.st_size)
                mtime = time.strftime("%Y-%m-%d %H:%M", time.localtime(entry.st_mtime))
                self.tree.insert("", tk.END, values=(entry.filename, size, ftype, mtime))
        except Exception as exc:
            self._on_status(_("SFTP Error"), str(exc))

    def _navigate(self) -> None:
        if not self._sftp:
            return
        sel = self.tree.selection()
        target = self._path_var.get().strip()
        if sel:
            item = self.tree.item(sel[0])
            name = item["values"][0]
            ftype = item["values"][2]
            if ftype in ("📁", "DIR"):
                target = f"{self._cwd.rstrip('/')}/{name}"
            else:
                return
        try:
            if target != self._cwd:
                self._sftp.listdir(target)
                self._cwd = target
            self.refresh()
        except Exception as exc:
            self._on_status(_("SFTP Error"), str(exc))

    def _download(self) -> None:
        if not self._sftp:
            return
        sel = self.tree.selection()
        if not sel:
            self._on_status("SFTP", "Select a file to download.")
            return
        item = self.tree.item(sel[0])
        name = item["values"][0]
        ftype = item["values"][2]
        if ftype in ("📁", "DIR"):
            self._on_status("SFTP", "Directory download not supported.")
            return
        local = filedialog.asksaveasfilename(initialfile=name)
        if not local:
            return
        remote = f"{self._cwd.rstrip('/')}/{name}"
        try:
            self._sftp.get(remote, local)
            self._on_status(_("SFTP"), _("Downloaded → {}", local))
        except Exception as exc:
            self._on_status(_("SFTP Error"), str(exc))

    def _upload(self) -> None:
        if not self._sftp:
            return
        local = filedialog.askopenfilename()
        if not local:
            return
        name = os.path.basename(local)
        remote = f"{self._cwd.rstrip('/')}/{name}"
        try:
            self._sftp.put(local, remote)
            self._on_status(_("SFTP"), _("Uploaded → {}", remote))
            self.refresh()
        except Exception as exc:
            self._on_status(_("SFTP Error"), str(exc))

    @staticmethod
    def _fmt_size(n: int) -> str:
        for unit in ("B", "KB", "MB", "GB"):
            if n < 1024:
                return f"{n:.1f} {unit}"
            n /= 1024
        return f"{n:.1f} TB"


# ═══════════════════════════════════════════════════════════════════════════════
# Connection Dialog
# ═══════════════════════════════════════════════════════════════════════════════

class ConnectDialog(tk.Toplevel):
    """Styled connection dialog."""

    def __init__(self, parent: tk.Widget, profile: dict | None = None):
        super().__init__(parent, bg=C["bg"])
        self.title(_("SSH Connection") if profile is None else _("Edit Profile"))
        self.result: dict | None = None
        self._profile = profile or {}
        self.transient(parent)
        self.grab_set()
        self.resizable(False, False)
        self.configure(bg=C["bg"])

        frame = ttk.Frame(self, style="Surface.TFrame", padding=20)
        frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frame, text=_("Connection Settings"), style="Heading.TLabel").grid(
            row=0, column=0, columnspan=2, sticky=tk.W, pady=(0, 14))

        row = 1
        fields = [
            ("Profile Name:", "name", 35),
            ("Host:",          "host", 35),
            ("Port:",          "port", 10),
            ("Username:",      "username", 35),
        ]
        self._vars: dict[str, tk.StringVar] = {}
        for label, key, width in fields:
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky=tk.W, pady=3)
            self._vars[key] = tk.StringVar(value=str(self._profile.get(key, "")))
            ttk.Entry(frame, textvariable=self._vars[key], width=width).grid(
                row=row, column=1, sticky=tk.EW, pady=3, padx=(12, 0))
            row += 1

        # auth method
        ttk.Label(frame, text=_("Auth:")).grid(row=row, column=0, sticky=tk.W, pady=3)
        self._auth_method = tk.StringVar(value=self._profile.get("auth", "password"))
        af = ttk.Frame(frame, style="TFrame")
        af.grid(row=row, column=1, sticky=tk.W, pady=3, padx=(12, 0))
        ttk.Radiobutton(af, text=_("Password"), variable=self._auth_method,
                        value="password", command=self._toggle_auth).pack(side=tk.LEFT)
        ttk.Radiobutton(af, text=_("Key File"), variable=self._auth_method,
                        value="key", command=self._toggle_auth).pack(side=tk.LEFT, padx=16)
        row += 1

        # password
        self._pw_frame = ttk.Frame(frame, style="TFrame")
        self._pw_frame.grid(row=row, column=0, columnspan=2, sticky=tk.EW, pady=3)
        ttk.Label(self._pw_frame, text=_("Password:")).pack(side=tk.LEFT)
        self._password = tk.StringVar(value=self._profile.get("password", ""))
        ttk.Entry(self._pw_frame, textvariable=self._password, show="•", width=28).pack(
            side=tk.LEFT, padx=8, fill=tk.X, expand=True)
        row += 1

        # key file
        self._key_frame = ttk.Frame(frame, style="TFrame")
        self._key_frame.grid(row=row, column=0, columnspan=2, sticky=tk.EW, pady=3)
        ttk.Label(self._key_frame, text=_("Key File:")).pack(side=tk.LEFT)
        self._keyfile = tk.StringVar(value=self._profile.get("keyfile", ""))
        ttk.Entry(self._key_frame, textvariable=self._keyfile, width=20).pack(
            side=tk.LEFT, padx=8, fill=tk.X, expand=True)
        ttk.Button(self._key_frame, text=_("Browse"), style="Small.TButton",
                   command=self._browse_key).pack(side=tk.LEFT)
        row += 1

        # key passphrase
        self._key_pass_frame = ttk.Frame(frame, style="TFrame")
        self._key_pass_frame.grid(row=row, column=0, columnspan=2, sticky=tk.EW, pady=3)
        ttk.Label(self._key_pass_frame, text=_("Passphrase:")).pack(side=tk.LEFT)
        self._key_pass = tk.StringVar(value=self._profile.get("key_pass", ""))
        ttk.Entry(self._key_pass_frame, textvariable=self._key_pass, show="•", width=28).pack(
            side=tk.LEFT, padx=8, fill=tk.X, expand=True)
        row += 1

        # buttons
        btn_frame = ttk.Frame(frame, style="TFrame")
        btn_frame.grid(row=row, column=0, columnspan=2, pady=(20, 0), sticky=tk.EW)
        ttk.Button(btn_frame, text=_("Cancel"), style="TButton",
                   command=self.destroy).pack(side=tk.RIGHT, padx=4)
        ttk.Button(btn_frame, text=_("Save Profile"), style="TButton",
                   command=self._on_save).pack(side=tk.RIGHT, padx=4)
        ttk.Button(btn_frame, text=_("Connect"), style="Accent.TButton",
                   command=self._on_ok).pack(side=tk.RIGHT, padx=4)

        frame.columnconfigure(1, weight=1)
        self._toggle_auth()

        self.bind("<Return>", lambda e: self._on_ok())
        self.bind("<Escape>", lambda e: self.destroy())

    def _toggle_auth(self) -> None:
        st = tk.NORMAL if self._auth_method.get() == "password" else tk.DISABLED
        for w in self._pw_frame.winfo_children():
            try:
                w.config(state=st)
            except Exception:
                pass
        st2 = tk.NORMAL if self._auth_method.get() == "key" else tk.DISABLED
        for w in self._key_frame.winfo_children():
            try:
                w.config(state=st2)
            except Exception:
                pass
        for w in self._key_pass_frame.winfo_children():
            try:
                w.config(state=st2)
            except Exception:
                pass

    def _browse_key(self) -> None:
        path = filedialog.askopenfilename(
            title=_("Select Private Key"),
            filetypes=[("All Files", "*.*"), ("PEM", "*.pem"), ("Key", "*.key")])
        if path:
            self._keyfile.set(path)

    def _collect(self) -> dict:
        try:
            port = int(self._vars["port"].get())
        except ValueError:
            port = DEFAULT_PORT
        return {
            "name": self._vars["name"].get().strip(),
            "host": self._vars["host"].get().strip(),
            "port": port,
            "username": self._vars["username"].get().strip(),
            "auth": self._auth_method.get(),
            "password": self._password.get(),
            "keyfile": self._keyfile.get().strip(),
            "key_pass": self._key_pass.get(),
        }

    def _on_ok(self) -> None:
        profile = self._collect()
        if not profile["host"]:
            messagebox.showwarning(_("Validation"), _("Host is required."), parent=self)
            return
        if not profile["username"]:
            messagebox.showwarning(_("Validation"), _("Username is required."), parent=self)
            return
        self.result = profile
        self.destroy()

    def _on_save(self) -> None:
        profile = self._collect()
        if not profile["host"]:
            messagebox.showwarning(_("Validation"), _("Host is required."), parent=self)
            return
        name = profile["name"]
        if not name:
            name = f"{profile['username']}@{profile['host']}"
            profile["name"] = name
        save_profile(profile)
        messagebox.showinfo(_("Saved"), _("Profile '{}' saved.", name), parent=self)


# ═══════════════════════════════════════════════════════════════════════════════
# Session Tab
# ═══════════════════════════════════════════════════════════════════════════════

class SessionFrame(ttk.Frame):
    """One tab = one SSH session."""

    def __init__(self, parent: ttk.Notebook, app: "SSHGUI", profile: dict):
        super().__init__(parent, style="TFrame")
        self._app = app
        self._profile = profile
        self._ssh: paramiko.SSHClient | None = None
        self._channel: paramiko.Channel | None = None
        self._sftp: paramiko.SFTPClient | None = None
        self._recv_thread: threading.Thread | None = None
        self._running = False
        self._read_queue: queue.Queue[bytes | None] = queue.Queue()

        # ── top bar ──
        bar = ttk.Frame(self, style="Toolbar.TFrame")
        bar.pack(fill=tk.X)

        lbl_text = f"{profile['username']}@{profile['host']}:{profile['port']}"
        self._status_indicator = tk.Canvas(bar, width=12, height=12,
                                           bg=C["crust"], highlightthickness=0)
        self._status_indicator.pack(side=tk.LEFT, padx=(10, 4), pady=6)
        self._draw_dot("#585b70")  # grey = disconnected
        self._status_label = ttk.Label(bar, text=lbl_text, style="TLabel")
        self._status_label.pack(side=tk.LEFT, pady=4)

        ttk.Button(bar, text=_("SFTP"), style="Small.TButton",
                   command=self._toggle_sftp).pack(side=tk.RIGHT, padx=(2, 4), pady=3)
        ttk.Button(bar, text=_("✕ Disconnect"), style="Small.TButton",
                   command=self.disconnect).pack(side=tk.RIGHT, padx=(2, 0), pady=3)

        # ── main area ──
        self._paned = tk.PanedWindow(self, orient=tk.HORIZONTAL,
                                     sashwidth=3, bg=C["border"])
        self._paned.pack(fill=tk.BOTH, expand=True)

        self._terminal = AnsiTerminal(self._paned)
        self._paned.add(self._terminal, stretch="always")

        self._terminal.setup_context_menu()
        self._terminal.text.bind("<Configure>", self._on_terminal_resize, add="+")
        self._terminal.text.bind("<Control-MouseWheel>", self._on_font_zoom)
        self._terminal.text.bind("<Control-Button-4>", lambda e: self._terminal.zoom_in())
        self._terminal.text.bind("<Control-Button-5>", lambda e: self._terminal.zoom_out())

        self._sftp_browser = SFTPBrowser(self._paned, on_status=self._show_status)
        self._sftp_visible = False

        # ── input bar ──
        input_frame = ttk.Frame(self, style="Toolbar.TFrame")
        input_frame.pack(fill=tk.X)
        prompt = ttk.Label(input_frame, text="❯", style="Accent.TLabel",
                           font=_font(size=11, bold=True))
        prompt.pack(side=tk.LEFT, padx=(10, 4), pady=(2, 6))
        self._input_entry = ttk.Entry(input_frame, font=_font(size=11))
        self._input_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10), pady=(2, 6))
        self._input_entry.bind("<Return>", self._on_input)
        self._input_entry.bind("<Up>", self._history_up)
        self._input_entry.bind("<Down>", self._history_down)
        self._input_entry.bind("<Control-c>", self._send_ctrl_c)
        self._input_entry.focus_set()

        self._history: list[str] = []
        self._history_idx: int = -1

        self._connect()

    # ── label ──────────────────────────────────────────────────────────────

    def tab_label(self) -> str:
        return self._profile.get("name") or f"{self._profile['username']}@{self._profile['host']}"

    # ── dot indicator ─────────────────────────────────────────────────────

    def _draw_dot(self, color: str) -> None:
        c = self._status_indicator
        c.delete("all")
        c.create_oval(1, 1, 11, 11, fill=color, outline="", tags="dot")

    # ── resize / zoom ─────────────────────────────────────────────────────

    def _on_terminal_resize(self, event: tk.Event | None = None) -> None:
        if self._channel and self._running:
            cols, rows = self._terminal.dimensions()
            try:
                self._channel.resize_pty(width=cols, height=rows)
            except Exception:
                pass

    def _on_font_zoom(self, event: tk.Event) -> None:
        delta = 1 if event.delta > 0 else -1
        self._terminal._zoom(delta)
        self._on_terminal_resize()

    # ── connection ────────────────────────────────────────────────────────

    def _connect(self) -> None:
        self._terminal.write_line(
            _("Connecting to {}@{}:{} ...", self._profile['username'], self._profile['host'], self._profile['port']),
            "fg_3")
        threading.Thread(target=self._connect_thread, daemon=True).start()

    def _connect_thread(self) -> None:
        try:
            ssh = paramiko.SSHClient()
            ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            connect_kwargs: dict = {
                "hostname": self._profile["host"],
                "port": self._profile.get("port", DEFAULT_PORT),
                "username": self._profile["username"],
                "timeout": 15,
            }
            if self._profile.get("auth") == "key":
                keyfile = self._profile.get("keyfile", "")
                key_pass = self._profile.get("key_pass") or None
                if keyfile and Path(keyfile).is_file():
                    for key_class in (
                        paramiko.RSAKey, paramiko.Ed25519Key,
                        paramiko.ECDSAKey, paramiko.DSSKey,
                    ):
                        try:
                            pkey = key_class.from_private_key_file(keyfile, password=key_pass)
                            connect_kwargs["pkey"] = pkey
                            break
                        except Exception:
                            continue
                    else:
                        raise SSHException(_("Unable to load private key: {}", keyfile))
                else:
                    raise FileNotFoundError(_("Key file not found: {}", keyfile))
            else:
                connect_kwargs["password"] = self._profile.get("password", "")

            ssh.connect(**connect_kwargs)
            self._ssh = ssh

            chan = ssh.invoke_shell(term="xterm-256color", width=120, height=40)
            chan.settimeout(0.0)
            self._channel = chan
            self._running = True

            self._recv_thread = threading.Thread(target=self._reader_loop, daemon=True)
            self._recv_thread.start()

            self._terminal.after(RECONNECT_DELAY_MS, self._poll_queue)

            self._terminal.write_line(_("Connected."), "fg_2")
            self._update_status(C["green"], _("Connected"))

        except AuthenticationException:
            self._terminal.write_line(_("Authentication failed."), "fg_1")
            self._update_status(C["red"], _("Auth failed"))
        except BadHostKeyException:
            self._terminal.write_line(_("Host key verification failed."), "fg_1")
            self._update_status(C["red"], _("Bad host key"))
        except SSHException as exc:
            self._terminal.write_line(_("SSH error: {}", exc), "fg_1")
            self._update_status(C["red"], _("SSH error"))
        except FileNotFoundError as exc:
            self._terminal.write_line(str(exc), "fg_1")
            self._update_status(C["red"], _("Key not found"))
        except OSError as exc:
            self._terminal.write_line(_("Network error: {}", exc), "fg_1")
            self._update_status(C["red"], _("Network error"))
        except Exception as exc:
            self._terminal.write_line(_("Error: {}", exc), "fg_1")
            self._update_status(C["red"], _("Error"))

    def _reader_loop(self) -> None:
        while self._running and self._channel is not None:
            try:
                if self._channel.recv_ready():
                    data = self._channel.recv(READ_CHUNK_SIZE)
                    if data:
                        self._read_queue.put(data)
                else:
                    time.sleep(0.02)
            except Exception:
                self._read_queue.put(None)
                break

    def _poll_queue(self) -> None:
        if not self._running:
            return
        try:
            while True:
                data = self._read_queue.get_nowait()
                if data is None:
                    self._terminal.write_line(_("Connection closed."), "fg_3")
                    self._update_status(C["border"], _("Disconnected"))
                    self._running = False
                    return
                self._terminal.feed(data)
        except queue.Empty:
            pass
        self._terminal.after(RECONNECT_DELAY_MS, self._poll_queue)

    def disconnect(self) -> None:
        self._running = False
        try:
            if self._channel:
                self._channel.close()
        except Exception:
            pass
        try:
            if self._ssh:
                self._ssh.close()
        except Exception:
            pass
        self._channel = None
        self._ssh = None
        self._sftp = None
        self._sftp_browser.set_sftp(None)
        self._terminal.write_line(_("Disconnected."), "fg_3")
        self._update_status(C["border"], _("Disconnected"))

    def destroy(self) -> None:
        self.disconnect()
        super().destroy()

    # ── input ─────────────────────────────────────────────────────────────

    def _on_input(self, event: tk.Event) -> str:
        text = self._input_entry.get()
        self._input_entry.delete(0, tk.END)
        if text.strip():
            self._history.append(text)
            self._history_idx = len(self._history)
        if self._channel and self._running:
            try:
                self._channel.send(text + "\n")
            except Exception as exc:
                self._terminal.write_line(_("Send error: {}", exc), "fg_1")
        return "break"

    def _send_ctrl_c(self, event: tk.Event) -> str:
        if self._channel and self._running:
            try:
                self._channel.send("\x03")
            except Exception:
                pass
            self._terminal.write_line("^C", "fg_3")
        return "break"

    def _history_up(self, event: tk.Event) -> None:
        if self._history and self._history_idx > 0:
            self._history_idx -= 1
            self._input_entry.delete(0, tk.END)
            self._input_entry.insert(0, self._history[self._history_idx])

    def _history_down(self, event: tk.Event) -> None:
        if self._history_idx < len(self._history) - 1:
            self._history_idx += 1
            self._input_entry.delete(0, tk.END)
            self._input_entry.insert(0, self._history[self._history_idx])
        else:
            self._history_idx = len(self._history)
            self._input_entry.delete(0, tk.END)

    # ── SFTP ──────────────────────────────────────────────────────────────

    def _toggle_sftp(self) -> None:
        if self._sftp_visible:
            self._paned.forget(self._sftp_browser)
            self._sftp_visible = False
        else:
            if not self._ssh or not self._ssh.get_transport():
                self._show_status("SFTP", "Not connected.")
                return
            if not self._sftp:
                try:
                    self._sftp = self._ssh.open_sftp()
                except Exception as exc:
                    self._show_status(_("SFTP Error"), str(exc))
                    return
            self._sftp_browser.set_sftp(self._sftp)
            self._paned.add(self._sftp_browser, stretch="never", minsize=350)
            self._sftp_visible = True

    # ── helpers ───────────────────────────────────────────────────────────

    def _show_status(self, title: str, msg: str) -> None:
        self._app.set_status(f"[{title}] {msg}")

    def _update_status(self, color: str, text: str) -> None:
        def _apply():
            self._draw_dot(color)
            lbl = f" {self._profile['username']}@{self._profile['host']}:{self._profile['port']}  —  {text}"
            self._status_label.config(text=lbl)
        self._terminal.after(0, _apply)


# ═══════════════════════════════════════════════════════════════════════════════
# Main Application
# ═══════════════════════════════════════════════════════════════════════════════

class SSHGUI(tk.Tk):
    """Main application window."""

    def __init__(self):
        super().__init__()
        self.title(_("SSH Remote Connection Tool"))
        self.geometry("1100x700")
        self.minsize(720, 420)
        self.configure(bg=C["bg"])

        _apply_theme(self)

        # ── menu ──
        menubar = tk.Menu(self, bg=C["surface"], fg=C["fg"],
                          activebackground=C["accent"], activeforeground=C["crust"],
                          font=_font(size=10), tearoff=0, borderwidth=0)
        self.config(menu=menubar)

        file_menu = tk.Menu(menubar, tearoff=0,
                            bg=C["surface"], fg=C["fg"],
                            activebackground=C["accent"],
                            activeforeground=C["crust"],
                            font=_font(size=10))
        file_menu.add_command(label=_("New Connection..."), command=self._new_connection,
                              accelerator="Ctrl+N")
        file_menu.add_command(label=_("Saved Profiles..."), command=self._manage_profiles)
        file_menu.add_separator()
        file_menu.add_command(label=_("Exit"), command=self.destroy)
        menubar.add_cascade(label=_("File"), menu=file_menu)

        conn_menu = tk.Menu(menubar, tearoff=0,
                            bg=C["surface"], fg=C["fg"],
                            activebackground=C["accent"],
                            activeforeground=C["crust"],
                            font=_font(size=10))
        self._profile_menu = tk.Menu(conn_menu, tearoff=0,
                                     bg=C["surface"], fg=C["fg"],
                                     activebackground=C["accent"],
                                     activeforeground=C["crust"],
                                     font=_font(size=10))
        conn_menu.add_cascade(label=_("Profiles"), menu=self._profile_menu)
        menubar.add_cascade(label=_("Connection"), menu=conn_menu)

        help_menu = tk.Menu(menubar, tearoff=0,
                            bg=C["surface"], fg=C["fg"],
                            activebackground=C["accent"],
                            activeforeground=C["crust"],
                            font=_font(size=10))
        help_menu.add_command(label=_("About"), command=self._about)

        # Language submenu
        lang_menu = tk.Menu(menubar, tearoff=0)
        lang_menu.add_command(label=_("English"), command=lambda: self._switch_language("en"))
        lang_menu.add_command(label="中文", command=lambda: self._switch_language("zh_CN"))
        help_menu.add_cascade(label=_("Language"), menu=lang_menu)

        menubar.add_cascade(label=_("Help"), menu=help_menu)

        self._build_profile_menu()

        # ── toolbar ──
        toolbar = ttk.Frame(self, style="Toolbar.TFrame")
        toolbar.pack(fill=tk.X)
        ttk.Button(toolbar, text="+  New", style="Small.TButton",
                   command=self._new_connection).pack(side=tk.LEFT, padx=(10, 2), pady=4)
        ttk.Button(toolbar, text=_("✕  Close Tab"), style="Small.TButton",
                   command=self._close_tab).pack(side=tk.LEFT, padx=2, pady=4)
        ttk.Separator(toolbar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=8, pady=4)
        self._tab_count_label = ttk.Label(toolbar, text="",
                                          style="TLabel", font=_font(size=9))
        self._tab_count_label.pack(side=tk.LEFT, padx=4, pady=4)

        # ── notebook + welcome ──
        self._notebook = ttk.Notebook(self)
        self._notebook.pack(fill=tk.BOTH, expand=True)
        self._notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)

        self._welcome = WelcomeFrame(self._notebook, self)

        # ── status bar ──
        self._status_var = tk.StringVar(value="Ready")
        status_bar = ttk.Label(self, textvariable=self._status_var,
                               style="StatusBar.TLabel", anchor=tk.W)
        status_bar.pack(fill=tk.X, side=tk.BOTTOM)

        self._show_welcome()

        # ── keyboard ──
        self.bind_all("<Control-n>", lambda e: self._new_connection())
        self.bind_all("<Control-w>", lambda e: self._close_tab())
        self.bind_all("<Control-Shift-Q>", lambda e: self.destroy())

        # CLI quick-connect
        if len(sys.argv) > 1 and "@" in sys.argv[1]:
            self.after(200, lambda: self._quick_connect(sys.argv[1]))

    # ── tab management ────────────────────────────────────────────────────

    def _has_sessions(self) -> bool:
        for idx in range(self._notebook.index(tk.END)):
            w = self._notebook.nametowidget(self._notebook.tabs()[idx])
            if isinstance(w, SessionFrame):
                return True
        return False

    def _show_welcome(self) -> None:
        if not self._has_sessions():
            self._notebook.add(self._welcome, text=_("🏠 Home"))
            self._tab_count_label.config(text="")
            self.set_status(_("Welcome — start a new connection or quick-connect"))

    def _hide_welcome(self) -> None:
        for idx in range(self._notebook.index(tk.END)):
            w = self._notebook.nametowidget(self._notebook.tabs()[idx])
            if w is self._welcome:
                self._notebook.forget(idx)
                break

    def _refresh_tab_count(self) -> None:
        count = sum(1 for idx in range(self._notebook.index(tk.END))
                    if isinstance(self._notebook.nametowidget(
                        self._notebook.tabs()[idx]), SessionFrame))
        self._tab_count_label.config(
            text=f"  {count} session{'s' if count != 1 else ''}")

    def _on_tab_changed(self, event: tk.Event) -> None:
        self._refresh_tab_count()
        current = self._notebook.select()
        if current:
            w = self._notebook.nametowidget(current)
            if isinstance(w, SessionFrame):
                host = w._profile.get("host", "")
                self.set_status(_("Connected to {}", host))

    def _open_session(self, profile: dict) -> None:
        self._hide_welcome()
        frame = SessionFrame(self._notebook, self, profile)
        self._notebook.add(frame, text=f"  {frame.tab_label()}  ")
        self._notebook.select(frame)
        idx = self._notebook.index(tk.END) - 1  # 0-based index for close button
        self.set_status(_("Connecting to {}...", profile['host']))
        self._refresh_tab_count()
        self._build_profile_menu()
        # add close button in tab
        self._add_tab_close_button(idx)
        self._notebook.bind("<Button-2>", lambda e: self._middle_click_close(e))

    def _add_tab_close_button(self, idx: int) -> None:
        """Add × button on the right side of a tab label."""
        # Reconfigure tab text with close marker
        frame = self._notebook.nametowidget(self._notebook.tabs()[idx])
        if not isinstance(frame, SessionFrame):
            return
        label_text = f"  {frame.tab_label()}   ✕"
        self._notebook.tab(idx, text=label_text)

    def _middle_click_close(self, event: tk.Event) -> None:
        idx = self._notebook.index(f"@{event.x},{event.y}")
        w = self._notebook.nametowidget(self._notebook.tabs()[idx])
        if isinstance(w, SessionFrame):
            w.disconnect()
            self._notebook.forget(idx)
            self._refresh_tab_count()
            if not self._has_sessions():
                self._show_welcome()

    def _new_connection(self, profile: dict | None = None) -> None:
        dlg = ConnectDialog(self, profile)
        self.wait_window(dlg)
        if dlg.result:
            self._open_session(dlg.result)

    def _close_tab(self) -> None:
        current = self._notebook.select()
        if current:
            w = self._notebook.nametowidget(current)
            if isinstance(w, SessionFrame):
                w.disconnect()
                self._notebook.forget(current)
                self._refresh_tab_count()
                if not self._has_sessions():
                    self._show_welcome()
                return
            if w is self._welcome:
                return
        self.set_status(_("Tab closed."))

    def _quick_connect(self, conn_str: str) -> None:
        match = re.match(r"^(.+)@([^:]+)(?::(\d+))?$", conn_str)
        if match:
            user, host, port = match.groups()
            self._open_session({
                "name": conn_str,
                "host": host,
                "port": int(port) if port else DEFAULT_PORT,
                "username": user,
                "auth": "password",
                "password": "",
                "keyfile": "",
                "key_pass": "",
            })

    # ── profiles ──────────────────────────────────────────────────────────

    def _build_profile_menu(self) -> None:
        self._profile_menu.delete(0, tk.END)
        profiles = load_profiles()
        if not profiles:
            self._profile_menu.add_command(label=_("(no saved profiles)"), state=tk.DISABLED)
        else:
            for p in profiles:
                name = p.get("name", f"{p['username']}@{p['host']}")
                self._profile_menu.add_command(
                    label=name,
                    command=lambda pp=p: self._open_session(pp.copy()))

    def _manage_profiles(self) -> None:
        profiles = load_profiles()
        if not profiles:
            messagebox.showinfo(_("Profiles"), _("No saved profiles."))
            return

        dlg = tk.Toplevel(self, bg=C["bg"])
        dlg.title(_("Saved Profiles"))
        dlg.transient(self)
        dlg.geometry("520x380")
        dlg.configure(bg=C["bg"])

        frame = ttk.Frame(dlg, style="Surface.TFrame", padding=12)
        frame.pack(fill=tk.BOTH, expand=True)
        ttk.Label(frame, text=_("Saved Profiles"), style="Heading.TLabel").pack(anchor=tk.W, pady=(0, 8))

        listbox = tk.Listbox(frame, font=_font(size=11),
                             bg=C["text_bg"], fg=C["fg"],
                             selectbackground=C["accent"],
                             selectforeground=C["crust"],
                             activestyle="none", borderwidth=0,
                             highlightthickness=0, relief=tk.FLAT)
        listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 8))

        for p in profiles:
            listbox.insert(tk.END, f"  {p.get('name', f'{p['username']}@{p['host']}')}")

        btn_frame = ttk.Frame(frame, style="TFrame")
        btn_frame.pack(side=tk.RIGHT, fill=tk.Y)

        def _connect():
            sel = listbox.curselection()
            if sel:
                self._open_session(profiles[sel[0]].copy())
                dlg.destroy()

        def _edit():
            sel = listbox.curselection()
            if sel:
                edit_dlg = ConnectDialog(dlg, profiles[sel[0]])
                dlg.wait_window(edit_dlg)
                listbox.delete(0, tk.END)
                for p in load_profiles():
                    listbox.insert(tk.END, f"  {p.get('name', f'{p['username']}@{p['host']}')}")

        def _delete():
            sel = listbox.curselection()
            if sel and messagebox.askyesno(_("Delete"), _("Delete this profile?"), parent=dlg):
                delete_profile(profiles[sel[0]].get("name", ""))
                listbox.delete(sel[0])
                del profiles[sel[0]]

        ttk.Button(btn_frame, text=_("Connect"), style="Accent.TButton",
                   command=_connect).pack(pady=3)
        ttk.Button(btn_frame, text=_("Edit"), style="TButton",
                   command=_edit).pack(pady=3)
        ttk.Button(btn_frame, text=_("Delete"), style="Danger.TButton",
                   command=_delete).pack(pady=3)

    def set_status(self, text: str) -> None:
        self._status_var.set(text)

    def _switch_language(self, lang: str) -> None:
        """Switch UI language and prompt a restart."""
        set_language(lang)
        messagebox.showinfo(
            _("Language"),
            _("Language changed to {}. Please restart the application for all changes to take effect.").format(lang))

    def _about(self) -> None:
        messagebox.showinfo(
            _("About"),
            _("SSH Remote Connection Tool\n\n"
            "Built with Python, tkinter, and paramiko.\n"
            "Dark theme • ANSI / 256-colour • Multi-tab • SFTP"),
        )


# ═══════════════════════════════════════════════════════════════════════════════
# Entry point
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    app = SSHGUI()
    app.mainloop()


if __name__ == "__main__":
    main()