import argparse
import logging

from . import config
from .brain import Brain
from .llm import build_provider
from .memory import Memory
from .tools import ToolRegistry, default_tools


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--terminal", action="store_true", help="chat without the window")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s: %(message)s")

    tools = ToolRegistry(default_tools(), lambda q: input(f"{q} [y/N] ").lower() == "y")
    try:
        llm = build_provider(config.LLM, config.API_KEY, config.MODEL, config.OLLAMA_MODEL)
    except RuntimeError as exc:
        raise SystemExit(str(exc))
    brain = Brain(llm, Memory(config.DB_PATH), tools, config.personality())

    if not args.terminal:
        from .ui import run
        return run(brain)
    while (text := input("You: ").strip()) not in ("exit", "quit"):
        if text:
            try:
                print("Nova:", brain.chat(text))
            except Exception as exc:
                print("[error]", exc)


if __name__ == "__main__":
    main()
