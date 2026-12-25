#!/usr/bin/env python3
"""capture.py - render an agent TUI in a headless PTY and dump what a copy would contain.

Usage:
  PYTHONPATH=/tmp/opencode/paste-probe/lib python3 capture.py \
      --cmd "opencode" --cols 80 --rows 50 --prompt "..." [--out DIR]

What it does:
  1. spawns the command on a fresh PTY of the given size (it becomes a full
     terminal session leader, so alternate-screen TUIs behave normally);
  2. answers the terminal capability queries a real terminal would answer
     (DA1, CPR, kitty keyboard flags, XTVERSION, OSC 1/4/10/11, DECRQM, XTGETTCAP);
  3. types the prompt, waits for output to go idle, dumps the emulated screen;
  4. writes raw.bin (bytes the TUI wrote), screen.txt (rows with markers) and
     copy.txt (the text kitty-style copy would produce: soft-wrapped rows join,
     every other row ends in a hard newline).

Exit codes: 0 ok, 2 usage, 3 runtime (no output / child died).
No files are written outside --out (default /tmp/opencode/paste-probe/out).
"""
import argparse
import fcntl
import os
import pty
import re
import select
import signal
import struct
import sys
import termios
import time

sys.path.insert(0, os.environ.get("PYTE_LIB", "/tmp/opencode/paste-probe/lib"))
import pyte  # noqa: E402

ESC = "\x1b"


class WrapScreen(pyte.Screen):
    """Screen that records which rows were soft-wrapped (terminal autowrap)."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.soft_wrap = [False] * self.lines

    def _mark(self):
        if self.cursor.x >= self.columns and pyte.modes.DECAWM in self.mode:
            self.soft_wrap[self.cursor.y] = True

    def draw(self, data):
        for ch in data:
            self._mark()
            super().draw(ch)

    def _scroll_up(self, top, bottom):
        if top == 0 and self.lines > 0 and self.soft_wrap:
            self.soft_wrap.pop(0)
            self.soft_wrap.append(False)

    def index(self):
        top, bottom = self.margins or pyte.screens.Margins(0, self.lines - 1)
        scrolled = self.cursor.y == bottom
        super().index()
        if scrolled:
            self._scroll_up(top, bottom)

    def reverse_index(self):
        top, bottom = self.margins or pyte.screens.Margins(0, self.lines - 1)
        scrolled = self.cursor.y == top
        super().reverse_index()
        if scrolled and top == 0:
            self.soft_wrap.pop()
            self.soft_wrap.insert(0, False)

    def reset(self):
        super().reset()
        self.soft_wrap = [False] * self.lines


QUERY_REPLIES = [
    # (regex on raw output, builder for the reply)
    (r"\x1b\[c", lambda m: f"{ESC}[?62;22c"),                      # DA1
    (r"\x1b\[>c", lambda m: f"{ESC}[>1;4000;0c"),                  # DA2
    (r"\x1b\[6n", "cursor-report"),                                # CPR
    (r"\x1b\[\?u", lambda m: f"{ESC}[?1u"),                        # kitty flags query
    (r"\x1b\[>0q", lambda m: f"{ESC}P>|kitty(0.42.0){ESC}\\"),     # XTVERSION
    (r"\x1b\]11;\x07", lambda m: f"{ESC}]11;rgb:2222/2222/2222\x07"),
    (r"\x1b\]10;\x07", lambda m: f"{ESC}]10;rgb:e0e0/e0e0/e0e0\x07"),
    (r"\x1b\]11;?\x1b\\", lambda m: f"{ESC}]11;rgb:2222/2222/2222{ESC}\\"),
    (r"\x1b\]10;?\x1b\\", lambda m: f"{ESC}]10;rgb:e0e0/e0e0/e0e0{ESC}\\"),
    (r"\x1bP\+q[0-9a-fA-F]+(?:\x1b\\)", lambda m: f"{ESC}P0+r{ESC}\\"),
]


def respond(master, raw_tail, screen):
    """Answer terminal queries seen in raw_tail."""
    replies = []
    for pat, rep in QUERY_REPLIES:
        for m in re.finditer(pat, raw_tail):
            if rep == "cursor-report":
                replies.append(f"{ESC}[{screen.cursor.y + 1};{screen.cursor.x + 1}R")
            else:
                replies.append(rep(m))
    for m in re.finditer(r"\x1b\[\?(\d+)\$p", raw_tail):
        replies.append(f"{ESC}[?{m.group(1)};2$y")
    for m in re.finditer(r"\x1b\]4;(\d+);\?\x1b\\", raw_tail):
        replies.append(f"{ESC}]4;{m.group(1)};rgb:8080/8080/8080{ESC}\\")
    if replies:
        try:
            os.write(master, "".join(replies).encode())
        except OSError:
            pass


def dump(screen, out_dir, tag):
    rows = []
    for y in range(screen.lines):
        line = screen.display[y]
        rows.append((line.rstrip(), screen.soft_wrap[y]))
    with open(os.path.join(out_dir, f"screen-{tag}.txt"), "w", encoding="utf-8") as f:
        f.write(f"size {screen.columns}x{screen.lines}  tag {tag}\n")
        for y, (text, wrapped) in enumerate(rows):
            marker = "¬" if wrapped else " "
            vis = text.replace(" ", "\u00b7")
            f.write(f"{y:02d}{marker}|{vis}\n")
    # kitty-style copy: join soft-wrapped rows, newline at every hard row end
    parts = []
    for y, (text, wrapped) in enumerate(rows):
        if not text and not wrapped:
            continue
        parts.append(text)
        if not wrapped:
            parts.append("\n")
    copied = "".join(parts).rstrip("\n")
    with open(os.path.join(out_dir, f"copy-{tag}.txt"), "w", encoding="utf-8") as f:
        f.write(copied)
    return copied


def idle_read(master, screen, raw, out_dir, tag, idle_s, max_s, started):
    last = time.time()
    tail = ""
    while time.time() - started < max_s:
        r, _, _ = select.select([master], [], [], 0.2)
        if r:
            try:
                chunk = os.read(master, 65536)
            except OSError:
                break
            if not chunk:
                break
            raw.extend(chunk)
            screen.feed(chunk.decode("utf-8", "replace"))
            tail = bytes(raw)[-4000:].decode("utf-8", "replace")
            respond(master, tail, screen)
            last = time.time()
        elif time.time() - last > idle_s:
            break
    dump(screen, out_dir, tag)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cmd", required=True)
    ap.add_argument("--cwd", default="/tmp/opencode/paste-probe/project")
    ap.add_argument("--cols", type=int, default=80)
    ap.add_argument("--rows", type=int, default=50)
    ap.add_argument("--prompt", default="")
    ap.add_argument("--out", default="/tmp/opencode/paste-probe/out")
    ap.add_argument("--boot-idle", type=float, default=4.0)
    ap.add_argument("--boot-max", type=float, default=40.0)
    ap.add_argument("--reply-idle", type=float, default=4.0)
    ap.add_argument("--reply-max", type=float, default=180.0)
    ap.add_argument("--pre-keys", default="")  # literal keys to send after boot
    ap.add_argument("--pre-delay", type=float, default=1.5)
    ap.add_argument("--send", default="", help="steps: DELAY:KEY[,DELAY:KEY...] with UP DOWN ENTER ESC TAB CTRL-C CTRL-O CTRL-R or literal text")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    env = dict(os.environ)
    for k in list(env):
        if k.startswith(("OPENCODE_SESSION", "OPENCODE_TERMINAL", "OPENCODE_SERVER")):
            env.pop(k)
    env.setdefault("TERM", "xterm-256color")
    env["COLORTERM"] = "truecolor"
    env.pop("CLAUDE_CODE_DISABLE_ALTERNATE_SCREEN", None)

    pid, master = pty.fork()
    if pid == 0:
        try:
            os.chdir(args.cwd)
            os.execvpe(args.cmd.split()[0], args.cmd.split(), env)
        except Exception:
            os._exit(127)

    fcntl.ioctl(master, termios.TIOCSWINSZ, struct.pack("HHHH", args.rows, args.cols, 0, 0))
    screen = WrapScreen(args.cols, args.rows)
    stream = pyte.Stream(screen)
    screen.feed = stream.feed
    raw = bytearray()

    t0 = time.time()
    idle_read(master, screen, raw, args.out, "boot", args.boot_idle, args.boot_max, t0)

    KEYMAP = {"UP": "\x1b[A", "DOWN": "\x1b[B", "RIGHT": "\x1b[C", "LEFT": "\x1b[D",
              "ENTER": "\r", "ESC": "\x1b", "TAB": "\t", "BACKTAB": "\x1b[Z",
              "CTRL-C": "\x03", "CTRL-O": "\x0f", "CTRL-R": "\x12", "SPACE": " "}
    if args.send:
        n = 0
        for step in args.send.split(","):
            delay, _, key = step.partition(":")
            time.sleep(float(delay) if delay else 0.2)
            payload = KEYMAP.get(key, key)
            os.write(master, payload.encode())
            idle_read(master, screen, raw, args.out, f"send{n}", 1.5, 12, time.time())
            n += 1

    if args.pre_keys:
        for ch in args.pre_keys:
            os.write(master, ch.encode())
            time.sleep(0.01)
        time.sleep(args.pre_delay)

    if args.prompt:
        typed = args.prompt
        for i in range(0, len(typed), 16):
            os.write(master, typed[i:i + 16].encode())
            time.sleep(0.008)
        time.sleep(0.3)
        os.write(master, b"\r")
        idle_read(master, screen, raw, args.out, "reply", args.reply_idle, args.reply_max, time.time())

    with open(os.path.join(args.out, "raw.bin"), "wb") as f:
        f.write(bytes(raw))

    try:
        os.write(master, b"\x03\x03")
        time.sleep(0.4)
        os.killpg(pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        os.killpg(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    print(f"wrote {args.out} ({len(raw)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
