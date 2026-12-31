import logging
from pathlib import Path
from typing import List, Optional, Type, TypeVar, Union

from google import genai
from pydantic import BaseModel

log = logging.getLogger(__name__)
PROMPTS = Path(__file__).parent / "prompts"
# The SDK has no time limit by default, and repeats a request that timed out four times.
HTTP_OPTIONS = {"timeout": 180_000, "retry_options": {"attempts": 2}}
# The SDK does not export these classes.
NO_ANSWER = ("APITimeoutError", "APIConnectionError")

Reply = TypeVar("Reply", bound=BaseModel)


class GeminiUnavailable(Exception):
    """None of the models could be used. It may work later."""


def _is_unavailable(error: Exception) -> bool:
    """True for a used up quota, an overloaded or silent service, or a retired model."""
    if type(error).__name__ in NO_ANSWER:
        return True
    status = getattr(error, "status_code", None) or 0
    return status in (404, 429) or status >= 500


class GeminiClient:
    def __init__(self, api_key: str, http_options: Optional[dict] = None):
        options = {**HTTP_OPTIONS, **(http_options or {})}
        self._client = genai.Client(api_key=api_key, http_options=options)

    def ask(
        self,
        models: List[str],
        prompt: str,
        content: Union[str, List[dict]],
        reply_type: Type[Reply],
    ) -> Reply:
        """
        Asks the first available model and returns its reply as a reply_type.

        prompt: name of a file in prompts/, sent as the system instruction.
        """
        instruction = (PROMPTS / f"{prompt}.md").read_text(encoding="utf-8")
        failures = []
        for model in models:
            try:
                interaction = self._client.interactions.create(
                    model=model,
                    system_instruction=instruction,
                    input=content,
                    response_format={
                        "type": "text",
                        "mime_type": "application/json",
                        "schema": reply_type.model_json_schema(),
                    },
                    store=False,
                )
            except Exception as error:
                if not _is_unavailable(error):
                    raise
                log.warning("%s is unavailable: %s", model, error)
                status = getattr(error, "status_code", None) or "no answer"
                failures.append(f"{model}: {status}")
            else:
                return reply_type.model_validate_json(interaction.output_text)
        raise GeminiUnavailable(f"No Gemini model is available ({', '.join(failures)})")
