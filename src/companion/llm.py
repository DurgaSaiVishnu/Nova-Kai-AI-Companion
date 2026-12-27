"""LLM providers. To add one, write a class with the same reply() method."""
import base64
import json
import logging
import threading
import time
from typing import Protocol
from urllib.request import Request, urlopen

from . import desktop
from .tools import ToolRegistry


class LLMProvider(Protocol):
    def reply(self, system: str, history: list[tuple[str, str]], tools: ToolRegistry) -> str: ...


class GeminiProvider:
    def __init__(self, api_key: str, model: str, fast: bool = False):
        from google import genai

        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is empty. Add it to the .env file.")
        # a time limit, so a stalled request can't leave "Working" on screen forever
        self.client = genai.Client(api_key=api_key, http_options={"timeout": 12000 if fast else 45000})
        self.delays = (None,) if fast else (2, 5, None)
        self.model = model

    def _generate(self, contents, settings):
        """Retries rate limits and server errors; F12 ends the wait."""
        from google.genai import errors

        for delay in self.delays:
            if settings.tools and desktop.stopped.is_set():
                return None
            try:
                return self.client.models.generate_content(
                    model=self.model, contents=contents, config=settings)
            except errors.APIError as exc:
                if delay is None or exc.code not in (500, 503):
                    raise
                desktop.stopped.wait(delay)

    def reply(self, system, history, tools, image=None, on_text=None):
        from google.genai import types

        contents = [
            types.Content(role="user" if role == "user" else "model",
                          parts=[types.Part(text=text)])
            for role, text in history
        ]
        if image:
            contents[-1].parts.append(types.Part.from_bytes(data=image, mime_type="image/png"))
        declarations = [
            types.FunctionDeclaration(name=t.name, description=t.description,
                                      parameters_json_schema=t.parameters)
            for t in tools.tools.values()
        ]
        settings = types.GenerateContentConfig(
            system_instruction=system,
            tools=[types.Tool(function_declarations=declarations)] if declarations else None,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )
        # Tool loop: model asks, we run, model sees the result.
        while True:  # no step limit; Stop or F12 ends it
            response = self._generate(contents, settings)
            if response is None:
                return "Okay, stopped."
            calls = response.function_calls
            if not calls:
                return response.text or "I ran the steps but got no summary. Please check the screen."
            contents.append(response.candidates[0].content)
            parts = []
            for c in calls:
                result = tools.execute(c.name, dict(c.args or {}))
                image = result if isinstance(result, bytes) else None
                parts.append(types.Part(function_response=types.FunctionResponse(
                    id=c.id, name=c.name,
                    response={"result": "Screenshot attached" if image else result})))
                if image:
                    parts.append(types.Part.from_bytes(data=image, mime_type="image/png"))
            contents.append(types.Content(role="user", parts=parts))
            if desktop.stopped.is_set():
                return "Okay, stopped."


def written_call(text: str, names) -> list | None:
    """Small models sometimes type the call out. Accept it only if it is the whole reply."""
    body = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```")
    body = body.replace("<tool_call>", "").replace("</tool_call>", "").strip()
    try:
        data = json.loads(body)
    except ValueError:
        return None
    if isinstance(data, dict) and data.get("name") in names \
            and isinstance(data.get("arguments"), dict):
        return [{"function": data}]
    return None


class OllamaProvider:
    """A model running on your own PC: no key, no quota."""

    def __init__(self, model: str, url: str = "http://localhost:11434/api/chat"):
        self.model, self.url = model, url

    def _stream(self, messages, on_text) -> str:
        body = {"model": self.model, "messages": messages, "stream": True,
                "think": False, "keep_alive": "30m", "options": {"num_ctx": 8192}}
        request = Request(self.url, json.dumps(body).encode(),
                          {"Content-Type": "application/json"})
        started, text = time.monotonic(), ""
        with urlopen(request, timeout=180) as response:
            for line in response:
                data = json.loads(line)
                delta = data.get("message", {}).get("content", "")
                if delta and not text:
                    logging.info("first token after %.2f s", time.monotonic() - started)
                text += delta
                on_text(delta)
                if data.get("done"):
                    logging.info("model load %.1f s, prompt %s tokens, total %.1f s",
                                 data.get("load_duration", 0) / 1e9,
                                 data.get("prompt_eval_count"),
                                 time.monotonic() - started)
        return text

    def warm_up(self) -> None:
        """Load the model in the background so the first switch isn't slow."""
        def load():
            try:
                self._chat([], [])
            except Exception as exc:
                logging.warning("local model not ready: %s", exc)

        threading.Thread(target=load, daemon=True).start()

    def _chat(self, messages, tools) -> dict:
        body = {"model": self.model, "messages": messages, "stream": False,
                "think": False, "keep_alive": "30m", "options": {"num_ctx": 8192}}
        if tools:
            body["tools"] = tools
        request = Request(self.url, json.dumps(body).encode(),
                          {"Content-Type": "application/json"})
        with urlopen(request, timeout=180) as response:
            return json.load(response)["message"]

    def reply(self, system, history, tools, image=None, on_text=None):
        messages = [{"role": "system", "content": system}]
        messages += [{"role": role, "content": text} for role, text in history]
        if image:
            messages[-1]["images"] = [base64.b64encode(image).decode()]
        declared = [{"type": "function", "function": {
            "name": t.name, "description": t.description, "parameters": t.parameters}}
            for t in tools.tools.values()]
        if on_text and not declared:
            return self._stream(messages, on_text)
        while not (declared and desktop.stopped.is_set()):
            message = self._chat(messages, declared)
            calls = message.get("tool_calls") or written_call(
                message.get("content") or "", tools.tools)
            if not calls:
                return message.get("content") or "Done, but I have nothing to add."
            messages.append(message)
            for call in calls:
                name = call["function"]["name"]
                result = tools.execute(name, call["function"].get("arguments") or {})
                image = result if isinstance(result, bytes) else None
                messages.append({"role": "tool", "tool_name": name,
                                 "content": "Screenshot follows" if image else result})
                if image:
                    messages.append({"role": "user", "content": "The screenshot.",
                                     "images": [base64.b64encode(image).decode()]})
        return "Okay, stopped."


class _Counting:
    """Wraps the tools to know whether anything was already done."""

    def __init__(self, registry):
        self.registry, self.tools, self.used = registry, registry.tools, False

    def execute(self, name, args):
        self.used = True
        return self.registry.execute(name, args)


class FallbackProvider:
    """Uses the first model; if it fails, the second, and stays there for a while."""

    def __init__(self, first, second, rest_seconds: int = 1800):
        self.first, self.second, self.rest = first, second, rest_seconds
        self.skip_until = 0.0

    def reply(self, system, history, tools, image=None, on_text=None):
        extra = {"image": image} if image else {}
        if on_text:
            extra["on_text"] = on_text
        if time.monotonic() >= self.skip_until:
            counted = _Counting(tools)
            try:
                return self.first.reply(system, history, counted, **extra)
            except Exception as exc:
                logging.warning("online model failed, using the local one: %s", exc)
                self.skip_until = time.monotonic() + self.rest
                if counted.used:  # don't repeat actions that already happened
                    return ("The online model failed partway through. Check what got done, "
                            "then ask me again and I'll use the local model.")
        return self.second.reply(system, history, tools, **extra)


def build_provider(kind: str, api_key: str, gemini_model: str, ollama_model: str):
    local = OllamaProvider(ollama_model)
    if kind == "ollama" or (kind == "auto" and not api_key):
        local.warm_up()
        return local
    if kind == "gemini":
        return GeminiProvider(api_key, gemini_model)
    local.warm_up()
    return FallbackProvider(GeminiProvider(api_key, gemini_model, fast=True), local)
