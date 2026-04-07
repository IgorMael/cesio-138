"""
Pretty terminal output helpers.
"""

import sys
from typing import List, Optional

# ANSI colors (disabled on non-tty or Windows without VT)
_COLOR = hasattr(sys.stdout, "isatty") and sys.stdout.isatty()

_RESET = "\033[0m" if _COLOR else ""
_BOLD = "\033[1m" if _COLOR else ""
_GREEN = "\033[92m" if _COLOR else ""
_YELLOW = "\033[93m" if _COLOR else ""
_RED = "\033[91m" if _COLOR else ""
_CYAN = "\033[96m" if _COLOR else ""
_DIM = "\033[2m" if _COLOR else ""


def step(number: int, total: int, message: str):
    """Print a numbered step header."""
    print(f"\n{_BOLD}{_CYAN}[{number}/{total}]{_RESET} {_BOLD}{message}{_RESET}")


def info(message: str):
    print(f"  {_DIM}→{_RESET} {message}")


def success(message: str):
    print(f"  {_GREEN}✓{_RESET} {message}")


def warn(message: str):
    print(f"  {_YELLOW}⚠{_RESET} {message}")


def error(message: str):
    print(f"  {_RED}✗{_RESET} {message}")


def fatal(message: str):
    print(f"\n{_RED}{_BOLD}ERROR:{_RESET} {message}")


def prompt_choice(question: str, options: List[str], default: int = 1) -> int:
    """
    Show a numbered menu and return the 1-based index of the user's choice.

    Parameters
    ----------
    question : header text
    options : list of option labels (displayed as [1] ... [2] ...)
    default : 1-based default selection (shown as [recommended])
    """
    print(f"\n  {_BOLD}{question}{_RESET}")
    for i, opt in enumerate(options, 1):
        tag = f" {_GREEN}(recommended){_RESET}" if i == default else ""
        print(f"    [{i}] {opt}{tag}")

    while True:
        try:
            raw = input(f"\n  Enter choice [1-{len(options)}] (default {default}): ").strip()
            if not raw:
                return default
            choice = int(raw)
            if 1 <= choice <= len(options):
                return choice
        except (ValueError, EOFError):
            pass
        error(f"Please enter a number between 1 and {len(options)}.")


def prompt_path(message: str) -> str:
    """Ask the user for a file path."""
    while True:
        try:
            raw = input(f"  {message}: ").strip()
            if raw:
                return raw
        except EOFError:
            pass
        error("Please enter a valid path.")


def confirm(question: str, default: bool = True) -> bool:
    """Yes/no confirmation prompt."""
    hint = "Y/n" if default else "y/N"
    try:
        raw = input(f"  {question} [{hint}]: ").strip().lower()
    except EOFError:
        return default
    if not raw:
        return default
    return raw in ("y", "yes")
