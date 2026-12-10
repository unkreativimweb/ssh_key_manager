"""Terminal-UI: Tastatureingaben, Text-Prompts und Inline-Auswahlmenüs."""

from __future__ import annotations

import os
import sys

if os.name == "nt":
    import msvcrt
else:
    import select
    import termios
    import tty

from constants import BOLD, CYAN, DIM, HIDE_CURSOR, RED, RESET, SHOW_CURSOR


def enable_ansi_windows() -> None:
    """Aktiviert VT100-Sequenzen in älteren Windows-Konsolen."""
    if os.name == "nt":
        os.system("")


def read_key() -> str:
    """Liest einzelne Tastendrücke (inkl. Pfeiltasten) plattformübergreifend."""
    if os.name == "nt":
        ch = msvcrt.getch()
        if ch == b"\x03":
            raise KeyboardInterrupt
        if ch in (b"\r", b"\n"):
            return "ENTER"
        if ch in (b"\x00", b"\xe0"):
            code = msvcrt.getch()
            return {
                b"H": "UP",
                b"P": "DOWN",
                b"K": "LEFT",
                b"M": "RIGHT",
            }.get(code, "")
        return ch.decode("utf-8", errors="ignore")

    fd = sys.stdin.fileno()
    old_settings = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        ch = os.read(fd, 1)
        if ch == b"\x03":
            raise KeyboardInterrupt
        if ch in (b"\r", b"\n"):
            return "ENTER"
        if ch == b"\x1b":
            ready, _, _ = select.select([fd], [], [], 0.05)
            if not ready:
                return "ESC"
            seq1 = os.read(fd, 1)
            if seq1 in (b"[", b"O"):
                ready2, _, _ = select.select([fd], [], [], 0.05)
                if ready2:
                    seq2 = os.read(fd, 1)
                    return {
                        b"A": "UP",
                        b"B": "DOWN",
                        b"C": "RIGHT",
                        b"D": "LEFT",
                    }.get(seq2, "")
            return "ESC"
        return ch.decode("utf-8", errors="ignore")
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)


def select_option(title: str, options: list[tuple[str, str]], horizontal: bool = False) -> int:
    """Minimalistisches Inline-Auswahlmenü (Pfeiltasten + Enter)."""
    idx = 0
    lines_drawn = 0
    max_label_len = max((len(label) for label, _ in options), default=0)

    def render() -> int:
        buf = [f"{BOLD}{CYAN}?{RESET} {BOLD}{title}{RESET} {DIM}(Pfeiltasten + Enter){RESET}"]
        if horizontal:
            parts = []
            for i, (label, _) in enumerate(options):
                if i == idx:
                    parts.append(f"{CYAN}{BOLD}[ ▸ {label} ]{RESET}")
                else:
                    parts.append(f"{DIM}  {label}  {RESET}")
            buf.append("  " + "   ".join(parts))
            desc = options[idx][1]
            if desc:
                buf.append(f"  {DIM}{desc}{RESET}")
        else:
            for i, (label, desc) in enumerate(options):
                if desc:
                    padded_label = f"{label:<{max_label_len}}\t"
                    suffix = f"{DIM}– {desc}{RESET}"
                else:
                    padded_label = label
                    suffix = ""

                if i == idx:
                    buf.append(f"  {CYAN}{BOLD}▸ {padded_label}{RESET}{suffix}")
                else:
                    buf.append(f"    {padded_label}{suffix}")
        output = "\n".join(buf)
        print(output, flush=True)
        return len(buf)

    sys.stdout.write(HIDE_CURSOR)
    sys.stdout.flush()
    try:
        lines_drawn = render()
        while True:
            key = read_key()
            if key in ("UP", "LEFT"):
                idx = (idx - 1) % len(options)
            elif key in ("DOWN", "RIGHT"):
                idx = (idx + 1) % len(options)
            elif key == "ENTER":
                return idx
            else:
                continue

            sys.stdout.write(f"\033[{lines_drawn}A\033[J")
            sys.stdout.flush()
            lines_drawn = render()
    finally:
        sys.stdout.write(SHOW_CURSOR)
        sys.stdout.flush()


def prompt_text(label: str, default: str = "", required: bool = True, validator=None) -> str:
    """Fragt Texteingabe mit optionalem Standardwert und Validierung ab."""
    hint = f" {DIM}[{default}]{RESET}" if default else ""
    while True:
        val = input(f"{BOLD}{CYAN}?{RESET} {label}{hint}: ").strip()
        if not val and default:
            val = default
        if required and not val:
            print(f"  {RED}Bitte einen Wert eingeben.{RESET}")
            continue
        if validator:
            err = validator(val)
            if err:
                print(f"  {RED}{err}{RESET}")
                continue
        return val