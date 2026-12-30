"""Model providers behind one method: complete(system, prompt) -> (text, tokens).

Adding another provider (such as a Copilot SDK adapter) means adding one class.
"""

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path


class ProviderError(RuntimeError):
    """The model could not be reached or gave an unusable response."""


class Pending(Exception):
    """A person has to fetch the reply (manual mode)."""


class OllamaProvider:
    """Local open-source models; nothing leaves the machine with the default URL."""

    def __init__(self, model: str, url: str, context: int, retries: int = 2) -> None:
        self.name, self.url, self.context, self.retries = model, url, context, retries

    def complete(self, system: str, prompt: str) -> tuple[str, int]:
        body = {
            "model": self.name,
            "stream": False,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "options": {"temperature": 0, "num_ctx": self.context},
        }
        request = urllib.request.Request(
            self.url.rstrip("/") + "/api/chat",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
        for attempt in range(self.retries + 1):
            try:
                with urllib.request.urlopen(request, timeout=600) as response:
                    data = json.load(response)
                used = data.get("prompt_eval_count", 0) + data.get("eval_count", 0)
                return data["message"]["content"], used
            except urllib.error.HTTPError as error:
                raise ProviderError(f"model server returned {error.code}; is it pulled?") from error
            except (urllib.error.URLError, TimeoutError) as error:
                if attempt == self.retries:
                    raise ProviderError("cannot reach the model server") from error
                time.sleep(2**attempt)
            except (KeyError, ValueError) as error:
                raise ProviderError("unexpected reply from the model server") from error
        raise ProviderError("no attempts were made")


class ManualProvider:
    """Writes the request to a file for Copilot Chat and reads the pasted reply."""

    name = "manual"
    context = 32_000

    def __init__(self, folder: Path | str = "var/assist/manual") -> None:
        self.folder = Path(folder)

    def complete(self, system: str, prompt: str) -> tuple[str, int]:
        key = hashlib.sha256(prompt.encode()).hexdigest()[:12]
        reply = self.folder / f"{key}.reply.txt"
        if reply.exists():
            return reply.read_text(encoding="utf-8-sig"), 0
        self.folder.mkdir(parents=True, exist_ok=True)
        request = self.folder / f"{key}.prompt.md"
        request.write_text(f"{system}\n\n{prompt}", encoding="utf-8")
        raise Pending(f"give {request} to Copilot and save its reply as {reply}")


def provider_from_env():
    kind = os.environ.get("LLM_PROVIDER", "ollama")
    if kind == "manual":
        return ManualProvider()
    if kind != "ollama":
        raise ProviderError(f"unknown LLM_PROVIDER {kind!r}")
    return OllamaProvider(
        os.environ.get("LLM_MODEL", "qwen2.5-coder:7b"),
        os.environ.get("OLLAMA_URL", "http://localhost:11434"),
        int(os.environ.get("LLM_CONTEXT", "8192")),
    )
