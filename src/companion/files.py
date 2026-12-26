"""Files and folders inside the user's own folders. Deleting goes to the Recycle Bin."""
import os
from pathlib import Path

from . import config

FOLDERS = ("Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos")
TEXT = {".txt", ".md", ".csv", ".json", ".py", ".c", ".cpp", ".java", ".html", ".css"}


def roots() -> list[Path]:
    home = Path.home()
    found = [base / f for base in (home, home / "OneDrive") for f in FOLDERS
             if (base / f).is_dir()]
    extra = os.getenv("NOVA_FOLDERS", "").split(";")
    return [p.resolve() for p in found + [Path(e) for e in extra if e.strip()]]


def resolve(path: str) -> Path:
    given = Path(path).expanduser()
    if not given.is_absolute():  # "Desktop/notes.txt" means the real Desktop
        named = {r.name.lower(): r for r in reversed(roots())}
        first = given.parts[0].lower() if given.parts else ""
        if first in named:
            given = named[first].joinpath(*given.parts[1:])
        else:
            given = Path.home() / "Documents" / "Nova" / given
    target = given.resolve()
    if ":" in target.name or not any(target.is_relative_to(r) for r in roots()):
        raise ValueError(f"Allowed folders: {', '.join(map(str, roots()))}")
    if target.is_relative_to(config.ROOT):  # never its own code or API key
        raise ValueError("I can't touch my own program folder")
    return target


def save_file(path: str, content: str) -> str:
    target = resolve(path)
    if target.suffix.lower() not in TEXT:
        raise ValueError(f"I can only write: {', '.join(sorted(TEXT))}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return f"Saved to {target}"


def make_folder(path: str) -> str:
    target = resolve(path)
    target.mkdir(parents=True, exist_ok=True)
    return f"Folder ready: {target}"


def delete_path(path: str) -> str:
    from send2trash import send2trash

    target = resolve(path)
    if target in roots() or any(r.is_relative_to(target) for r in roots()):
        raise ValueError("I won't delete a whole main folder")
    if not target.exists():
        return f"Error: {target} does not exist"
    send2trash(str(target))
    return f"Moved to Recycle Bin: {target}"


def read_file(path: str) -> str:
    return resolve(path).read_text(encoding="utf-8")[:20000]


def list_files(folder: str) -> str:
    target = resolve(folder or "Documents")
    names = [p.name + ("/" if p.is_dir() else "") for p in sorted(target.iterdir())]
    return f"{target}:\n" + ("\n".join(names[:200]) or "(empty)")
