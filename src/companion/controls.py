"""Find and click real buttons and menus through Windows UI Automation."""
import time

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


def matching_tabs(tabs: list[tuple[str, bool]], name: str) -> list[int]:
    """Which tabs to close. tabs = [(title, is_active)]; name may be a word or 'others'."""
    if name == "others":
        return [i for i, (_, active) in enumerate(tabs) if not active]
    return [i for i, (title, _) in enumerate(tabs) if name.lower() in title.lower()]


def _in_page(control) -> bool:
    """Websites have their own 'tabs'; only the browser's tab strip counts."""
    parent = control.parent()
    while parent is not None:
        if parent.element_info.control_type == "Document":
            return True
        parent = parent.parent()
    return False


def close_tab(name: str) -> str:
    """Close Brave tabs. Empty name = the current tab."""
    windows = desktop.app_windows("brave", desktop._windows(), desktop.program_of)
    if not windows:
        return "Error: Brave isn't open"
    if not name.strip():
        desktop.press_keys(f"#{windows[0][0]}", "ctrl+w")
        return "Closed the current tab."
    import comtypes
    comtypes.CoInitialize()
    from pywinauto import Desktop

    closed = []
    for hwnd, _ in windows[:1] if name == "others" else windows:
        window = Desktop(backend="uia").window(handle=hwnd)
        tabs = [t for t in window.descendants(control_type="TabItem") if not _in_page(t)]
        info = [(t.window_text(), bool(t.is_selected())) for t in tabs]
        for i in matching_tabs(info, name):
            if desktop.stopped.is_set():
                return "Stopped by the user (F12)."
            tabs[i].select()
            time.sleep(0.05)
            if tabs[i].is_selected():  # never press Ctrl+W on the wrong tab
                desktop.press_keys(f"#{hwnd}", "ctrl+w")
                closed.append(info[i][0])
    if not closed:
        return f"Error: no Brave tab matches '{name}'"
    return f"Closed {len(closed)} tab{'s' if len(closed) > 1 else ''}."
