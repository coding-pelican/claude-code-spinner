#!/usr/bin/env python3
"""
Claude Code Spinner - Cross-platform retro ASCII spinner overlay for Claude Code.

Renders NxM ASCII art spinners directly onto the terminal via /dev/tty writes,
independent of Claude Code's Ink rendering pipeline. Ink redraws its own region;
the spinner occupies space outside that region (or gets naturally overwritten).

Modes:
  hook        - Handle lifecycle events, manage overlay daemon
  statusline  - Render inline status line (fallback for minimal setups)
  overlay     - Run overlay daemon (launched automatically by hook)
  kill        - Kill running overlay daemon for a session
  list        - List available spinners
  preview     - Preview a spinner live in terminal
  init-config - Create default config.json
"""

import argparse
import json
import math
import os
import platform
import signal
import struct
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# ============================================================
# Spinner Library
# ============================================================

def _f1(chars, ms=100):
    return {"w": 1, "h": 1, "ms": ms, "frames": [[c] for c in chars]}

def _f1n(lines, ms=150):
    w = max(len(s) for s in lines) if lines else 1
    return {"w": w, "h": 1, "ms": ms, "frames": [[s] for s in lines]}

def _fmulti(frames, ms=200):
    h = max(len(f) for f in frames) if frames else 1
    w = max(len(line) for f in frames for line in f) if frames else 1
    return {"w": w, "h": h, "ms": ms, "frames": frames}


SPINNERS = {
    # ── 1x1 ────────────────────────────────────────────────
    "line":        _f1("|/-\\", 100),
    "dot_braille": _f1("⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏", 80),
    "quarter":     _f1("▖▘▝▗", 120),
    "circle":      _f1("◐◓◑◒", 120),
    "star":        _f1("✶✸✹✺✹✸", 100),
    "moon":        _f1("🌑🌒🌓🌔🌕🌖🌗🌘", 150),
    "arrow":       _f1("←↖↑↗→↘↓↙", 100),
    "toggle":      _f1("⊞⊟", 300),

    # ── 1xN ────────────────────────────────────────────────
    "crt_bar": _f1n([
        "[=   ]", "[==  ]", "[=== ]", "[ ===]",
        "[  ==]", "[   =]", "[  ==]", "[ ===]",
    ], 150),
    "bounce": _f1n([
        "[●    ]", "[ ●   ]", "[  ●  ]", "[   ● ]", "[    ●]",
        "[   ● ]", "[  ●  ]", "[ ●   ]",
    ], 120),
    "pulse": _f1n([
        "▰▱▱▱▱", "▰▰▱▱▱", "▰▰▰▱▱", "▰▰▰▰▱", "▰▰▰▰▰",
        "▱▰▰▰▰", "▱▱▰▰▰", "▱▱▱▰▰", "▱▱▱▱▰", "▱▱▱▱▱",
    ], 100),
    "wave": _f1n([
        "▁▂▃▄▅▆▇█", "█▁▂▃▄▅▆▇", "▇█▁▂▃▄▅▆", "▆▇█▁▂▃▄▅",
        "▅▆▇█▁▂▃▄", "▄▅▆▇█▁▂▃", "▃▄▅▆▇█▁▂", "▂▃▄▅▆▇█▁",
    ], 100),
    "fill": _f1n([
        "░░░░░░░░░░", "█░░░░░░░░░", "██░░░░░░░░", "███░░░░░░░",
        "████░░░░░░", "█████░░░░░", "██████░░░░", "███████░░░",
        "████████░░", "█████████░", "██████████",
        "█████████░", "████████░░", "███████░░░", "██████░░░░",
        "█████░░░░░", "████░░░░░░", "███░░░░░░░", "██░░░░░░░░",
        "█░░░░░░░░░",
    ], 80),
    "snake": _f1n([
        "╔════╗", "═╔═══╗", "══╔══╗", "═══╔═╗", "════╔╗",
        "════╗║", "════╝║", "═══╝═║", "══╝══║", "═╝═══║",
        "╝════║", "╚════║", "╚════╝", "╚═══╝═", "╚══╝══",
        "╚═╝═══", "╚╝════", "║╝════", "║╚════", "║═╚═══",
        "║══╚══", "║═══╚═", "║════╚", "╗════╚", "╔════╚",
    ], 60),
    "dot_trail": _f1n([
        "⠁⠂⠄⡀⢀⠠⠐⠈", "⠈⠁⠂⠄⡀⢀⠠⠐", "⠐⠈⠁⠂⠄⡀⢀⠠",
        "⠠⠐⠈⠁⠂⠄⡀⢀", "⢀⠠⠐⠈⠁⠂⠄⡀", "⡀⢀⠠⠐⠈⠁⠂⠄",
        "⠄⡀⢀⠠⠐⠈⠁⠂", "⠂⠄⡀⢀⠠⠐⠈⠁",
    ], 100),
    "meter": _f1n([
        "▕█     ▏", "▕ █    ▏", "▕  █   ▏", "▕   █  ▏",
        "▕    █ ▏", "▕     █▏", "▕    █ ▏", "▕   █  ▏",
        "▕  █   ▏", "▕ █    ▏",
    ], 100),
    "equalizer_1l": _f1n([
        "▁▃▅▇▅▃▁▁", "▁▁▃▅▇▅▃▁", "▁▁▁▃▅▇▅▃", "▃▁▁▁▃▅▇▅",
        "▅▃▁▁▁▃▅▇", "▇▅▃▁▁▁▃▅", "▅▇▅▃▁▁▁▃", "▃▅▇▅▃▁▁▁",
    ], 120),

    # ── 3x3 ────────────────────────────────────────────────
    "clock": _fmulti([
        ["┌─┐", "│╵│", "└─┘"],
        ["┌─┐", "│ ╴│", "└─┘"],
        ["┌─┐", "│╷│", "└─┘"],
        ["┌─┐", "│╶ │", "└─┘"],
    ], 250),
    "orbit": _fmulti([
        ["╔═╗", "║● ║", "╚═╝"],
        ["╔═╗", "║ ●║", "╚═╝"],
        ["╔●╗", "║  ║", "╚═╝"],
        ["╔═╗", "║  ║", "╚●╝"],
    ], 200),
    "scan_v": _fmulti([
        ["███", "░░░", "░░░"],
        ["░░░", "███", "░░░"],
        ["░░░", "░░░", "███"],
        ["░░░", "███", "░░░"],
    ], 200),
    "radar": _fmulti([
        ["╭─╮", "│╲ │", "╰─╯"],
        ["╭─╮", "│─ │", "╰─╯"],
        ["╭─╮", "│╱ │", "╰─╯"],
        ["╭─╮", "│ ││", "╰─╯"],
        ["╭─╮", "│ ╲│", "╰─╯"],
        ["╭─╮", "│ ─│", "╰─╯"],
        ["╭─╮", "│ ╱│", "╰─╯"],
        ["╭─╮", "│| │", "╰─╯"],
    ], 150),
    "diamond": _fmulti([
        [" ◆ ", "◇ ◇", " ◇ "],
        [" ◇ ", "◆ ◇", " ◇ "],
        [" ◇ ", "◇ ◇", " ◆ "],
        [" ◇ ", "◇ ◆", " ◇ "],
    ], 200),
    "rotate_box": _fmulti([
        ["┌─┐", "│ │", "└─┘"],
        ["╔═╗", "║ ║", "╚═╝"],
        ["╓─╖", "║ ║", "╙─╜"],
        ["╒═╕", "│ │", "╘═╛"],
    ], 300),

    # ── 5x3 ────────────────────────────────────────────────
    "monitor": _fmulti([
        ["┌───┐", "│▓▒░│", "└─┬─┘"],
        ["┌───┐", "│░▓▒│", "└─┬─┘"],
        ["┌───┐", "│▒░▓│", "└─┬─┘"],
    ], 200),
    "equalizer": _fmulti([
        ["▁▃▇▃▁", "█████", "▔▔▔▔▔"],
        ["▃▇▃▁▃", "█████", "▔▔▔▔▔"],
        ["▇▃▁▃▇", "█████", "▔▔▔▔▔"],
        ["▃▁▃▇▃", "█████", "▔▔▔▔▔"],
    ], 150),
    "waveform": _fmulti([
        ["╭╮   ", "│╰╮  ", "╰─╯  "],
        [" ╭╮  ", " │╰╮ ", " ╰─╯ "],
        ["  ╭╮ ", "  │╰╮", "  ╰─╯"],
        ["   ╭╮", "╮ │╰", "╯ ╰─"],
    ], 150),
    "cassette": _fmulti([
        ["┌───┐", "│◎ ◎│", "└───┘"],
        ["┌───┐", "│◉ ◎│", "└───┘"],
        ["┌───┐", "│◎ ◉│", "└───┘"],
        ["┌───┐", "│◉ ◉│", "└───┘"],
    ], 250),
    "terminal": _fmulti([
        ["┌───┐", "│>_ │", "└───┘"],
        ["┌───┐", "│>█ │", "└───┘"],
        ["┌───┐", "│>_ │", "└───┘"],
        ["┌───┐", "│>  │", "└───┘"],
    ], 400),

    # ── 7x5 ────────────────────────────────────────────────
    "retro_tv": _fmulti([
        ["┌─────┐", "│ ░▒▓ │", "│  ▓▒ │", "│ ▒░  │", "└──┬──┘"],
        ["┌─────┐", "│ ▓▒░ │", "│ ░▒▓ │", "│  ▓▒ │", "└──┬──┘"],
        ["┌─────┐", "│ ▒░  │", "│ ▓▒░ │", "│ ░▒▓ │", "└──┬──┘"],
    ], 200),
    "globe": _fmulti([
        ["  ╭─╮  ", " ╱ │ ╲ ", "│──┼──│", " ╲ │ ╱ ", "  ╰─╯  "],
        ["  ╭─╮  ", " ╱│  ╲ ", "│─┼───│", " ╲│  ╱ ", "  ╰─╯  "],
        ["  ╭─╮  ", " ╱  │╲ ", "│───┼─│", " ╲  │╱ ", "  ╰─╯  "],
        ["  ╭─╮  ", " ╱ │ ╲ ", "│──┼──│", " ╲ │ ╱ ", "  ╰─╯  "],
    ], 300),
    "crt_boot": _fmulti([
        ["┌─────┐", "│     │", "│ RUN │", "│     │", "└─────┘"],
        ["┌─────┐", "│░░░░░│", "│░RUN░│", "│░░░░░│", "└─────┘"],
        ["┌─────┐", "│▒▒▒▒▒│", "│▒RUN▒│", "│▒▒▒▒▒│", "└─────┘"],
        ["┌─────┐", "│▓▓▓▓▓│", "│▓RUN▓│", "│▓▓▓▓▓│", "└─────┘"],
        ["┌─────┐", "│█████│", "│█RUN█│", "│█████│", "└─────┘"],
        ["┌─────┐", "│▓▓▓▓▓│", "│▓RUN▓│", "│▓▓▓▓▓│", "└─────┘"],
        ["┌─────┐", "│▒▒▒▒▒│", "│▒RUN▒│", "│▒▒▒▒▒│", "└─────┘"],
        ["┌─────┐", "│░░░░░│", "│░RUN░│", "│░░░░░│", "└─────┘"],
    ], 150),
    "matrix": _fmulti([
        ["ﾊ ﾐ ﾋ ", " ﾎ ﾏ  ", "ﾑ  ﾒ ﾓ", "  ﾔ ﾕ ", "ﾖ ﾗ   "],
        [" ﾊ ﾐ  ", "ﾋ  ﾎ ﾏ", " ﾑ  ﾒ ", "ﾓ ﾔ  ﾕ", "  ﾖ ﾗ "],
        ["ﾐ  ﾊ  ", "  ﾋ ﾎ ", "ﾏ ﾑ  ﾒ", " ﾓ ﾔ  ", "ﾕ  ﾖ ﾗ"],
        ["  ﾐ ﾊ ", "ﾋ   ﾎ ", " ﾏ ﾑ  ", "ﾒ ﾓ ﾔ ", "  ﾕ ﾖ "],
    ], 150),

    # ── 9x3 ────────────────────────────────────────────────
    "scope": _fmulti([
        ["╔═══════╗", "║▁▂▃▂▁▂▃║", "╚═══════╝"],
        ["╔═══════╗", "║▂▃▂▁▂▃▂║", "╚═══════╝"],
        ["╔═══════╗", "║▃▂▁▂▃▂▁║", "╚═══════╝"],
        ["╔═══════╗", "║▂▁▂▃▂▁▂║", "╚═══════╝"],
    ], 120),
    "tape": _fmulti([
        ["╔═══════╗", "║ ◎══◎  ║", "╚═══════╝"],
        ["╔═══════╗", "║ ◉═◎   ║", "╚═══════╝"],
        ["╔═══════╗", "║ ◎═◉   ║", "╚═══════╝"],
        ["╔═══════╗", "║  ◎══◎ ║", "╚═══════╝"],
    ], 250),

    # ── 11x5 ───────────────────────────────────────────────
    "oscilloscope": _fmulti([
        ["╔═════════╗", "║         ║", "║ ╱╲╱╲    ║", "║         ║", "╚═════════╝"],
        ["╔═════════╗", "║         ║", "║  ╱╲╱╲   ║", "║         ║", "╚═════════╝"],
        ["╔═════════╗", "║         ║", "║   ╱╲╱╲  ║", "║         ║", "╚═════════╝"],
        ["╔═════════╗", "║         ║", "║    ╱╲╱╲ ║", "║         ║", "╚═════════╝"],
        ["╔═════════╗", "║         ║", "║   ╱╲╱╲  ║", "║         ║", "╚═════════╝"],
        ["╔═════════╗", "║         ║", "║  ╱╲╱╲   ║", "║         ║", "╚═════════╝"],
    ], 120),
    "big_radar": _fmulti([
        ["╔═════════╗", "║    │    ║", "║    │    ║", "║────┼────║", "╚═════════╝"],
        ["╔═════════╗", "║     ╱   ║", "║    ╱    ║", "║────┼────║", "╚═════════╝"],
        ["╔═════════╗", "║         ║", "║─────────║", "║────┼────║", "╚═════════╝"],
        ["╔═════════╗", "║         ║", "║    ╲    ║", "║────┼╲───║", "╚═════════╝"],
        ["╔═════════╗", "║         ║", "║    │    ║", "║────┼────║", "╚═════════╝"],
        ["╔═════════╗", "║         ║", "║   ╱     ║", "║──╱┼────║", "╚═════════╝"],
    ], 180),

    # ── 13x7 ───────────────────────────────────────────────
    "mainframe": _fmulti([
        ["╔═══════════╗", "║ ┌───────┐ ║", "║ │▓▒░▒▓▒░│ ║", "║ │░▓▒░▒▓▒│ ║", "║ └───────┘ ║", "║ [●][○][○] ║", "╚═══════════╝"],
        ["╔═══════════╗", "║ ┌───────┐ ║", "║ │░▓▒░▒▓▒│ ║", "║ │▒░▓▒░▒▓│ ║", "║ └───────┘ ║", "║ [○][●][○] ║", "╚═══════════╝"],
        ["╔═══════════╗", "║ ┌───────┐ ║", "║ │▒░▓▒░▒▓│ ║", "║ │▓▒░▓▒░▒│ ║", "║ └───────┘ ║", "║ [○][○][●] ║", "╚═══════════╝"],
    ], 200),
}


# ── Themes: size-ordered spinner progressions ──────────────
# Auto-sizer walks from largest to smallest, picks the first that fits.

THEMES = {
    "retro": [
        ((1, 1), "line"),
        ((6, 1), "crt_bar"),
        ((5, 3), "monitor"),
        ((7, 5), "crt_boot"),
        ((13, 7), "mainframe"),
    ],
    "digital": [
        ((1, 1), "dot_braille"),
        ((5, 1), "pulse"),
        ((4, 3), "orbit"),
        ((9, 3), "scope"),
        ((11, 5), "oscilloscope"),
    ],
    "minimal": [
        ((1, 1), "circle"),
        ((7, 1), "bounce"),
        ((4, 3), "clock"),
        ((5, 3), "terminal"),
    ],
    "wave": [
        ((1, 1), "star"),
        ((8, 1), "wave"),
        ((5, 3), "equalizer"),
        ((9, 3), "scope"),
        ((11, 5), "oscilloscope"),
    ],
    "matrix": [
        ((1, 1), "dot_braille"),
        ((8, 1), "dot_trail"),
        ((3, 3), "scan_v"),
        ((6, 5), "matrix"),
    ],
    "radar": [
        ((1, 1), "arrow"),
        ((8, 1), "meter"),
        ((4, 3), "radar"),
        ((11, 5), "big_radar"),
    ],
}


def get_spinner(name):
    return SPINNERS.get(name, SPINNERS["crt_bar"])


def get_frame_at(spinner, timestamp_ms=None):
    if timestamp_ms is None:
        timestamp_ms = int(time.time() * 1000)
    n = len(spinner["frames"])
    idx = int((timestamp_ms / spinner["ms"]) % n)
    return spinner["frames"][idx]


def auto_select_spinner(theme_name, avail_w, avail_h):
    """Pick the largest spinner from the theme that fits avail_w x avail_h."""
    theme = THEMES.get(theme_name, THEMES["retro"])
    for (w, h), name in reversed(theme):
        if w <= avail_w and h <= avail_h:
            return get_spinner(name), name
    _, name = theme[0]
    return get_spinner(name), name


# ============================================================
# Terminal I/O
# ============================================================

def open_tty_write():
    if sys.platform == "win32":
        try:
            return open("CON", "w", encoding="utf-8")
        except Exception:
            return None
    try:
        return open("/dev/tty", "w", encoding="utf-8")
    except Exception:
        return None


def query_terminal_size_ioctl():
    """ioctl TIOCGWINSZ → (rows, cols) or None."""
    try:
        import fcntl
        import termios
        with open("/dev/tty", "r") as f:
            result = fcntl.ioctl(f.fileno(), termios.TIOCGWINSZ, b'\x00' * 8)
            rows, cols = struct.unpack('HHHH', result)[:2]
            if rows > 0 and cols > 0:
                return rows, cols
    except Exception:
        pass
    return None


def get_terminal_size():
    """(rows, cols) via ioctl → os → stty → env → fallback."""
    r = query_terminal_size_ioctl()
    if r:
        return r

    try:
        cols, rows = os.get_terminal_size()
        if rows > 0 and cols > 0:
            return rows, cols
    except Exception:
        pass

    try:
        result = subprocess.run(
            ["stty", "size"], capture_output=True, text=True,
            stdin=open("/dev/tty"), timeout=2,
        )
        if result.returncode == 0:
            parts = result.stdout.strip().split()
            if len(parts) == 2:
                return int(parts[0]), int(parts[1])
    except Exception:
        pass

    try:
        rows = int(os.environ.get("LINES", 0))
        cols = int(os.environ.get("COLUMNS", 0))
        if rows > 0 and cols > 0:
            return rows, cols
    except Exception:
        pass

    return 24, 80


# ============================================================
# Config & State
# ============================================================

DEFAULT_CONFIG = {
    "spinner": "auto",
    "theme": "retro",
    "position": "top-right",
    "margin_row": 1,
    "margin_col": 2,
    "max_width_ratio": 0.25,
    "max_height_ratio": 0.33,
    "color": "1;36",
    "idle_clear": True,
    "statusline": {
        "enabled": False,
        "spinner": "crt_bar",
        "label": "CRT",
        "show_model": True,
        "show_git": True,
        "show_cost": True,
        "show_elapsed": True,
    },
}


def get_config_dir():
    env = os.environ.get("CLAUDE_SPINNER_DIR")
    if env:
        p = Path(env)
    else:
        p = Path.home() / ".claude" / "claude-code-spinner"
    p.mkdir(parents=True, exist_ok=True)
    return p


def load_config():
    cfg_path = get_config_dir() / "config.json"
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if cfg_path.exists():
        try:
            with open(cfg_path, "r", encoding="utf-8") as f:
                user = json.load(f)
            for k, v in user.items():
                if k == "statusline" and isinstance(v, dict):
                    cfg["statusline"] = {**DEFAULT_CONFIG["statusline"], **v}
                else:
                    cfg[k] = v
        except Exception:
            pass
    return cfg


def get_state_path(session_id):
    if not session_id:
        return None
    return get_config_dir() / f"{session_id}.state.json"


def save_state(session_id, state):
    p = get_state_path(session_id)
    if not p:
        return
    try:
        p.write_text(json.dumps(state), encoding="utf-8")
    except Exception:
        pass


def load_state(session_id):
    p = get_state_path(session_id)
    if not p or not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def get_pid_path(session_id):
    return get_config_dir() / f"{session_id}.overlay.pid"


def read_stdin_json():
    try:
        raw = sys.stdin.read()
        if not raw or not raw.strip():
            return None
        return json.loads(raw)
    except Exception:
        return None


def deep_get(obj, *keys, default=None):
    cur = obj
    for k in keys:
        if isinstance(cur, dict) and k in cur:
            cur = cur[k]
        else:
            return default
    return cur


# ============================================================
# Position & Sizing
# ============================================================

def compute_position(cfg, spinner_w, spinner_h, term_rows, term_cols):
    """→ (row, col), 1-indexed."""
    position = cfg.get("position", "top-right")
    margin_r = cfg.get("margin_row", 1)
    margin_c = cfg.get("margin_col", 2)

    if isinstance(position, dict):
        return position.get("row", 1), position.get("col", 1)

    pos = str(position).lower().replace("-", "").replace("_", "")

    r = (1 + margin_r) if "top" in pos else max(1, term_rows - spinner_h - margin_r + 1)
    c = (1 + margin_c) if "left" in pos else max(1, term_cols - spinner_w - margin_c + 1)
    return r, c


def compute_available_space(cfg, term_rows, term_cols):
    """Max spinner dimensions at the configured position."""
    margin_r = cfg.get("margin_row", 1)
    margin_c = cfg.get("margin_col", 2)
    max_w = min(term_cols - margin_c * 2, int(term_cols * cfg.get("max_width_ratio", 0.25)))
    max_h = min(term_rows - margin_r * 2, int(term_rows * cfg.get("max_height_ratio", 0.33)))
    return max(1, max_w), max(1, max_h)


# ============================================================
# Overlay Daemon
# ============================================================

def render_frame(tty, frame, row, col, color=None):
    buf = ["\033[s"]
    c_on = f"\033[{color}m" if color else ""
    c_off = "\033[0m" if color else ""
    for i, line in enumerate(frame):
        buf.append(f"\033[{row + i};{col}H{c_on}{line}{c_off}")
    buf.append("\033[u")
    tty.write("".join(buf))
    tty.flush()


def clear_area(tty, h, w, row, col):
    buf = ["\033[s"]
    blank = " " * (w + 2)
    for i in range(h):
        buf.append(f"\033[{row + i};{col}H{blank}")
    buf.append("\033[u")
    tty.write("".join(buf))
    tty.flush()


def run_overlay(session_id, cfg):
    tty = open_tty_write()
    if tty is None:
        sys.exit(1)

    spinner_name = cfg.get("spinner", "auto")
    theme = cfg.get("theme", "retro")
    color = cfg.get("color", "1;36")

    term_rows, term_cols = get_terminal_size()
    avail_w, avail_h = compute_available_space(cfg, term_rows, term_cols)

    if spinner_name == "auto":
        sp, resolved = auto_select_spinner(theme, avail_w, avail_h)
    else:
        sp = get_spinner(spinner_name)
        resolved = spinner_name

    row, col = compute_position(cfg, sp["w"], sp["h"], term_rows, term_cols)
    interval = sp["ms"] / 1000.0
    last_size = (term_rows, term_cols)
    poll_counter = 0

    def cleanup(signum=None, _frame=None):
        try:
            clear_area(tty, sp["h"], sp["w"], row, col)
        except Exception:
            pass
        try:
            tty.close()
        except Exception:
            pass
        sys.exit(0)

    signal.signal(signal.SIGTERM, cleanup)
    signal.signal(signal.SIGINT, cleanup)

    def handle_resize(signum=None, _frame=None):
        nonlocal term_rows, term_cols, avail_w, avail_h, sp, resolved, row, col
        try:
            clear_area(tty, sp["h"], sp["w"], row, col)
        except Exception:
            pass
        term_rows, term_cols = get_terminal_size()
        avail_w, avail_h = compute_available_space(cfg, term_rows, term_cols)
        if spinner_name == "auto":
            sp, resolved = auto_select_spinner(theme, avail_w, avail_h)
        row, col = compute_position(cfg, sp["w"], sp["h"], term_rows, term_cols)

    if hasattr(signal, "SIGWINCH"):
        signal.signal(signal.SIGWINCH, handle_resize)

    try:
        while True:
            frame_data = get_frame_at(sp)
            render_frame(tty, frame_data, row, col, color)
            time.sleep(interval)

            # Poll resize on platforms without SIGWINCH
            poll_counter += 1
            if poll_counter >= int(2.0 / max(interval, 0.01)):
                poll_counter = 0
                new_size = get_terminal_size()
                if new_size != last_size:
                    last_size = new_size
                    handle_resize()
    except (KeyboardInterrupt, SystemExit):
        cleanup()


def start_overlay_daemon(session_id, cfg):
    stop_overlay_daemon(session_id)

    script = str(Path(__file__).resolve())
    python = sys.executable
    pid_path = get_pid_path(session_id)

    if sys.platform == "win32":
        CREATE_NO_WINDOW = 0x08000000
        proc = subprocess.Popen(
            [python, script, "overlay", "--session-id", session_id],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW,
        )
        pid_path.write_text(str(proc.pid), encoding="utf-8")
    else:
        pid = os.fork()
        if pid == 0:
            os.setsid()
            pid2 = os.fork()
            if pid2 == 0:
                pid_path.write_text(str(os.getpid()), encoding="utf-8")
                devnull = os.open(os.devnull, os.O_RDWR)
                os.dup2(devnull, 0)
                run_overlay(session_id, cfg)
                os._exit(0)
            else:
                os._exit(0)
        else:
            os.waitpid(pid, 0)


def stop_overlay_daemon(session_id):
    pid_path = get_pid_path(session_id)
    if not pid_path.exists():
        return
    try:
        pid = int(pid_path.read_text(encoding="utf-8").strip())
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/F", "/PID", str(pid)],
                           capture_output=True, timeout=5)
        else:
            os.kill(pid, signal.SIGTERM)
    except (ProcessLookupError, ValueError, OSError):
        pass
    finally:
        try:
            pid_path.unlink()
        except Exception:
            pass


# ============================================================
# Hook Handler
# ============================================================

def handle_hook():
    payload = read_stdin_json()
    if not payload:
        return

    event = payload.get("hook_event_name", "")
    session_id = payload.get("session_id", "")
    now = datetime.now(timezone.utc).isoformat()

    busy = event == "UserPromptSubmit"
    idle_events = {"Stop", "StopFailure", "SessionEnd"}

    existing = load_state(session_id)
    started_at = now if busy else (existing.get("started_at_utc") if existing else None)

    state = {
        "session_id": session_id,
        "busy": busy,
        "started_at_utc": started_at,
        "updated_at_utc": now,
        "last_event": event,
        "cwd": payload.get("cwd"),
    }
    save_state(session_id, state)

    cfg = load_config()
    if busy:
        start_overlay_daemon(session_id, cfg)
    elif event in idle_events or event == "SessionStart":
        stop_overlay_daemon(session_id)


# ============================================================
# StatusLine (fallback)
# ============================================================

def ansi(code, text):
    return f"\033[{code}m{text}\033[0m"


def get_git_branch(directory):
    if not directory:
        return None
    try:
        r = subprocess.run(
            ["git", "-C", directory, "branch", "--show-current"],
            capture_output=True, text=True, timeout=3,
        )
        if r.returncode == 0:
            b = r.stdout.strip()
            return b if b else None
    except Exception:
        return None


def handle_statusline():
    payload = read_stdin_json()
    if not payload:
        return

    cfg = load_config().get("statusline", DEFAULT_CONFIG["statusline"])
    if not cfg.get("enabled", False):
        return

    session_id = payload.get("session_id", "")
    state = load_state(session_id)
    busy = state.get("busy", False) if state else False
    started_at = state.get("started_at_utc") if state else None

    sp = get_spinner(cfg.get("spinner", "crt_bar"))
    display = get_frame_at(sp)[0] if busy else "[DONE]"

    elapsed = "00:00"
    if busy and started_at:
        try:
            secs = max(0, int((datetime.now(timezone.utc) - datetime.fromisoformat(started_at)).total_seconds()))
            elapsed = f"{secs // 60:02d}:{secs % 60:02d}"
        except Exception:
            pass

    phase = "RUN" if busy else "IDLE"
    ws = deep_get(payload, "workspace", default={})
    cwd = deep_get(ws, "current_dir") or payload.get("cwd", "")
    repo = Path(cwd).name if cwd else "no-dir"
    model = deep_get(payload, "model", "display_name") or deep_get(payload, "model", "id") or "Claude"
    branch = get_git_branch(cwd) if cfg.get("show_git", True) else None
    cost_usd = deep_get(payload, "cost", "total_cost_usd")
    cost = f"${float(cost_usd):.2f}" if cost_usd is not None and cfg.get("show_cost", True) else None

    lc, sc, pc = ("38;5;214", "1;32", "1;33") if busy else ("38;5;244",) * 3
    sep = ansi("38;5;238", "│")
    label = cfg.get("label", "CRT")

    parts = [ansi(lc, label), ansi(sc, display), ansi(pc, phase)]
    if cfg.get("show_elapsed", True):
        parts.append(ansi("38;5;250", elapsed))
    if cfg.get("show_model", True):
        parts.append(ansi("38;5;39", model))
    parts.append(ansi("38;5;111", repo))
    if branch:
        parts.append(ansi("38;5;180", f"git:{branch}"))
    if cost:
        parts.append(ansi("38;5;246", cost))

    if sys.platform == "win32":
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
    sys.stdout.write(f" {sep} ".join(parts) + "\n")
    sys.stdout.flush()


# ============================================================
# List / Preview
# ============================================================

def list_spinners():
    groups = {}
    for name, sp in sorted(SPINNERS.items()):
        key = (sp["w"], sp["h"])
        groups.setdefault(key, []).append(name)

    for (w, h) in sorted(groups.keys(), key=lambda x: (x[0] * x[1], x[0])):
        names = groups[(w, h)]
        print(f"\n  {ansi('1;36', f'{w}x{h}')} ({len(names)} variants)")
        for name in names:
            sp = SPINNERS[name]
            sample = sp["frames"][0][0][:24]
            print(f"    {ansi('1;33', name):30s}  {sp['ms']:3d}ms  {sample}")

    print(f"\n  {ansi('1;35', 'Themes')} (auto-size progressions)")
    for tname, entries in sorted(THEMES.items()):
        chain = " → ".join(f"{name}({w}x{h})" for (w, h), name in entries)
        print(f"    {ansi('1;33', tname):30s}  {chain}")
    print()


def preview_spinner(name, duration=5.0):
    sp = get_spinner(name)
    h = sp["h"]
    print(f"  {name} ({sp['w']}x{sp['h']}, {sp['ms']}ms, {len(sp['frames'])} frames)\n")

    if h == 1:
        try:
            end = time.time() + duration
            while time.time() < end:
                sys.stdout.write(f"\r  {get_frame_at(sp)[0]}  ")
                sys.stdout.flush()
                time.sleep(sp["ms"] / 1000.0)
        except KeyboardInterrupt:
            pass
        print()
    else:
        for _ in range(h):
            print()
        try:
            end = time.time() + duration
            while time.time() < end:
                frame = get_frame_at(sp)
                sys.stdout.write(f"\033[{h}A")
                for line in frame:
                    sys.stdout.write(f"\r  {line}\033[K\n")
                sys.stdout.flush()
                time.sleep(sp["ms"] / 1000.0)
        except KeyboardInterrupt:
            pass
        print()


# ============================================================
# Main
# ============================================================

def main():
    parser = argparse.ArgumentParser(description="Claude Code Spinner")
    sub = parser.add_subparsers(dest="mode")

    sub.add_parser("hook")
    sub.add_parser("statusline")

    p = sub.add_parser("overlay")
    p.add_argument("--session-id", default="default")

    p = sub.add_parser("kill")
    p.add_argument("--session-id", default="default")

    sub.add_parser("list")

    p = sub.add_parser("preview")
    p.add_argument("name", nargs="?", default="crt_bar")
    p.add_argument("--duration", type=float, default=5.0)

    sub.add_parser("init-config")

    args = parser.parse_args()

    if args.mode == "hook":
        handle_hook()
    elif args.mode == "statusline":
        handle_statusline()
    elif args.mode == "overlay":
        run_overlay(args.session_id, load_config())
    elif args.mode == "kill":
        stop_overlay_daemon(args.session_id)
    elif args.mode == "list":
        list_spinners()
    elif args.mode == "preview":
        preview_spinner(args.name, args.duration)
    elif args.mode == "init-config":
        p = get_config_dir() / "config.json"
        if not p.exists():
            p.write_text(json.dumps(DEFAULT_CONFIG, indent=2), encoding="utf-8")
            print(f"Created: {p}")
        else:
            print(f"Exists: {p}")
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
