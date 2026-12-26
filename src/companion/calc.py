"""Sums: worked out in Python, then keyed into Calculator so you can watch."""
import ast
import operator
import re
import time

from . import desktop

OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
       ast.Div: operator.truediv}
WORDS = (("multiplied by", "*"), ("times", "*"), ("into", "*"), ("divided by", "/"),
         ("plus", "+"), ("minus", "-"), ("×", "*"), ("÷", "/"), ("x", "*"))
KEYS = {**{str(d): 0x60 + d for d in range(10)},  # number pad
        "*": 0x6A, "+": 0x6B, "-": 0x6D, ".": 0x6E, "/": 0x6F}


def normalise(text: str) -> str | None:
    text = text.lower().replace(",", "")
    for word, symbol in WORDS:
        text = text.replace(word, symbol)
    text = text.replace(" ", "")
    return text if re.fullmatch(r"\d+(\.\d+)?([-+*/]\d+(\.\d+)?)+", text) else None


def evaluate(expression: str) -> float:
    def walk(node):
        if isinstance(node, ast.Constant):
            return node.value
        return OPS[type(node.op)](walk(node.left), walk(node.right))

    return walk(ast.parse(expression, mode="eval").body)


def calculate(expression: str) -> str:
    sum_ = normalise(expression)
    if not sum_:
        return "Error: give numbers with + - * / only"
    try:
        answer = f"{evaluate(sum_):.10g}"
    except ZeroDivisionError:
        return "You can't divide by zero."
    # Standard Calculator works left to right, so only show sums with one operator
    if len(re.findall(r"[-+*/]", sum_)) == 1:
        try:
            _show(sum_)
        except Exception as exc:
            return f"{sum_} = {answer} (couldn't use the Calculator window: {exc})"
    return f"{sum_} = {answer}"


def _show(sum_: str) -> None:
    from . import tools

    tools.open_app("calculator")
    hwnd = desktop._focus("Calculator")
    user32 = desktop._user32()
    for code in [27, *(KEYS[c] for c in sum_), 13]:  # Esc, the sum, Enter
        if desktop.stopped.is_set() or user32.GetForegroundWindow() != hwnd:
            return
        user32.keybd_event(code, 0, 0, 0)
        user32.keybd_event(code, 0, 2, 0)
        time.sleep(0.05)
