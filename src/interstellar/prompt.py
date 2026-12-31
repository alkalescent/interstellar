"""Read a line at a hidden prompt, and refuse a paste that has more than one.

getpass stops at the first line break, and the rest of a paste is dropped or
goes to the shell. The first line of a mnemonic pasted as two lines can be a
valid mnemonic of another wallet, so the line counts only after what follows it.
"""

import os
import sys
import time
from collections.abc import Callable

# A terminal that is asked to puts START and END around a paste, which tells the
# paste's line breaks from the Enter key
PASTE_ON, PASTE_OFF = b"\x1b[?2004h", b"\x1b[?2004l"
START, END = "\x1b[200~", "\x1b[201~"

# Other terminals send a paste as if it was typed, so a line break ends the
# input only after this many seconds without another key
QUIET = 0.25


def read_line() -> str:
    """Read one line from the terminal without showing it.

    Returns:
        The line, without its line break.

    Raises:
        EOFError: If the input ends before there is a line.
        ValueError: If the input has more than one line.
    """
    line = _read_input().strip("\r\n")
    if "\n" in line or "\r" in line:
        raise ValueError("The input has more than one line")
    return line


def _collect(read: Callable[[float | None], str | None]) -> str:
    """Collect what is typed and pasted until the Enter key and a quiet moment.

    Args:
        read: Returns the next characters, or None when none came within the
            given seconds. It waits without a limit when it is given None.

    Returns:
        The input with its line breaks, and with corrections applied.

    Raises:
        EOFError: If Ctrl-D is the first key.
        KeyboardInterrupt: If Ctrl-C is a key.
    """
    text = ""
    pasting = entered = False
    while (keys := read(QUIET if entered else None)) is not None:
        for key in keys:
            text += key
            if text.endswith(START):
                text, pasting = text.removesuffix(START), True
            elif text.endswith(END):
                text, pasting = text.removesuffix(END), False
            elif key in "\r\n":
                entered = not pasting
            elif key in "\b\x7f":  # Backspace
                text = text[:-2]
            elif key == "\x15":  # Ctrl-U deletes the line
                text = ""
            elif key == "\x17":  # Ctrl-W deletes a word
                text = "".join(text[:-1].rstrip().rpartition(" ")[:2])
            elif key == "\x03":  # Ctrl-C, maybe in a paste that is still coming
                while read(QUIET) is not None:
                    pass
                raise KeyboardInterrupt
            elif key == "\x04":  # Ctrl-D
                text = text[:-1]
                if not text:
                    raise EOFError
    return text


if sys.platform == "win32":
    import msvcrt

    def _read_input() -> str:
        """Read the input from the console."""

        def read(seconds: float | None) -> str | None:
            end = time.monotonic() + (seconds or 0)
            while seconds is not None and not msvcrt.kbhit():
                if time.monotonic() > end:
                    return None
                time.sleep(0.01)
            key = msvcrt.getwch()
            if key in "\0\xe0":  # An arrow or a function key, sent as two
                msvcrt.getwch()
                return ""
            return key

        return _collect(read)

else:
    import select
    import termios
    import tty

    def _read_input() -> str:
        """Read the input from the terminal, or from a pipe if there is none."""
        try:
            terminal = os.open("/dev/tty", os.O_RDWR | os.O_NOCTTY)
        except OSError:
            if not sys.stdin.isatty():
                text = sys.stdin.read()
                if not text:
                    raise EOFError from None
                return text
            terminal = os.dup(sys.stdin.fileno())

        def read(seconds: float | None) -> str | None:
            if not select.select([terminal], [], [], seconds)[0]:
                return None
            keys = os.read(terminal, 4096)
            if not keys:
                raise EOFError
            return keys.decode(errors="replace")

        # Without TERM, or with a dumb one, the sequences would show as text
        marks = os.environ.get("TERM", "dumb") != "dumb"
        before, hidden = termios.tcgetattr(terminal), termios.tcgetattr(terminal)
        # Reading by the key also lifts the terminal's limit on a line, which is
        # 1,024 bytes on macOS: a few shares are longer
        tty.cfmakecbreak(hidden)
        # Ctrl-Z is no signal here, since the input would show after a return
        hidden[tty.LFLAG] &= ~termios.ISIG
        try:
            termios.tcsetattr(terminal, termios.TCSAFLUSH, hidden)
            if marks:
                os.write(terminal, PASTE_ON)
            return _collect(read)
        finally:
            # This drops keys that came late, so none of them reach the shell
            termios.tcsetattr(terminal, termios.TCSAFLUSH, before)
            if marks:
                os.write(terminal, PASTE_OFF)
            os.close(terminal)
