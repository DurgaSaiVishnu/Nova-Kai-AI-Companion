"""Create a file and fill it in VS Code while you watch."""
import shutil
import subprocess
import time
from pathlib import Path

from . import desktop, files


def code_exe() -> str | None:
    """The real Code.exe, so file names never pass through a command shell."""
    launcher = shutil.which("code")
    exe = Path(launcher).parent.parent / "Code.exe" if launcher else None
    return str(exe) if exe and exe.is_file() else None


def write_in_vscode(path: str, content: str) -> str:
    target = files.resolve(path)
    exe = code_exe()
    if not exe:
        files.save_file(path, content)
        return f"Error: saved {target}, but I couldn't find VS Code"
    files.save_file(path, "")
    subprocess.Popen([exe, str(target)])
    time.sleep(3)  # let VS Code open the file
    lines = content.splitlines(keepends=True)
    pause = min(0.25, 8 / max(1, len(lines)))  # at most about 8 seconds in all
    written = ""
    for line in lines:
        if desktop.stopped.is_set():
            return f"Stopped while writing {target}"
        written += line
        files.save_file(path, written)  # VS Code reloads it as it grows
        time.sleep(pause)
    return f"Wrote {len(lines)} lines to {target} in VS Code"
