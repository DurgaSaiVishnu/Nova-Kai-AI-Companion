"""LLM providers. To add one, write a class with the same reply() method."""
from typing import Protocol

from . import desktop
from .tools import ToolRegistry


class LLMProvider(Protocol):
    def reply(self, system: str, history: list[tuple[str, str]], tools: ToolRegistry) -> str: ...


class GeminiProvider:
    def __init__(self, api_key: str, model: str, ):
        from google import genai

        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is empty. Add it to the .env file.")
        self.client = genai.Client(api_key=api_key)
        self.model = model

    def _generate(self, contents, settings):
        """Retries rate limits and server errors; F12 ends the wait."""
        from google.genai import errors

        for delay in (5, 15, 30, None):
            if desktop.stopped.is_set():
                return None
            try:
                return self.client.models.generate_content(
                    model=self.model, contents=contents, config=settings)
            except errors.APIError as exc:
                if delay is None or exc.code not in (429, 500, 503):
                    raise
                desktop.stopped.wait(delay)

    def reply(self, system, history, tools):
        from google.genai import types

        contents = [
            types.Content(role="user" if role == "user" else "model",
                          parts=[types.Part(text=text)])
            for role, text in history
        ]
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
