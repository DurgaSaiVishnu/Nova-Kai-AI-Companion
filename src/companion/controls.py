"""Find and click real buttons and menus through Windows UI Automation."""
from . import desktop

CLICKABLE = {"Button", "MenuItem", "TabItem", "ListItem", "CheckBox",
             "RadioButton", "Hyperlink", "TreeItem", "ComboBox", "Edit"}


def _controls(window: str):
    import comtypes
    comtypes.CoInitialize()  # each worker thread needs this
    from pywinauto import Desktop
    from pywinauto.timings import Timings

    Timings.after_clickinput_wait = 0.01

    hwnd = desktop._focus(window)
    desktop.refuse_shells(hwnd)
    found = Desktop(backend="uia").window(handle=hwnd).descendants()
    return [c for c in found
            if c.element_info.control_type in CLICKABLE and c.window_text().strip()]


def list_controls(window: str, search: str) -> str:
    lines = [f"{c.element_info.control_type}: {c.window_text()}" for c in _controls(window)]
    lines = [l for l in lines if search.lower() in l.lower()]
    return "\n".join(lines[:150]) or "No clickable controls found; try look_at_screen"


def click_control(window: str, names: str) -> str:
    controls = _controls(window)
    targets = []
    for name in (n.strip() for n in names.split(";") if n.strip()):
        matches = [c for c in controls if c.window_text().lower() == name.lower()]
        if len(matches) != 1:  # check everything before clicking anything
            return f"Error: {len(matches)} controls are called '{name}'. Use list_controls."
        targets.append(matches[0])
    for target in targets:
        if desktop.stopped.is_set():
            return "Stopped by the user (F12)."
        try:
            target.invoke()  # instant, no mouse movement
        except Exception:
            target.click_input()
    return f"Clicked {names}. Check the result, then tell the user."
