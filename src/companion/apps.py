"""Find installed apps the same way the Start menu lists them."""
import json
import subprocess
from functools import lru_cache

# Command shells and system editors stay closed to the model
BLOCKED = ("powershell", "command prompt", "terminal", "registry editor")


@lru_cache(maxsize=1)
def installed() -> dict[str, str]:
    """{app name: app id}. The command is fixed: nothing from the model goes into it."""
    command = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
               "Get-StartApps | ConvertTo-Json")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", command],
                         capture_output=True, timeout=30, check=True).stdout
    items = json.loads(out.decode("utf-8-sig"))
    return {i["Name"]: i["AppID"] for i in (items if isinstance(items, list) else [items])}


def match(wanted: str, names) -> list[str]:
    """Best matching names: exact, then starts with, then contains."""
    wanted = wanted.strip().lower()
    allowed = [n for n in names if not any(b in n.lower() for b in BLOCKED)]
    if not wanted:
        return []
    for test in (str.__eq__, str.startswith, str.__contains__):
        found = [n for n in allowed if test(n.lower(), wanted)]
        if found:
            return found
    return []
