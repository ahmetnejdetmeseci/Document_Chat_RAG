import json

import httpx


class OllamaError(RuntimeError):
    pass


class OllamaService:
    def __init__(self, url, model, timeout=180):
        self.url = url.rstrip("/")
        self.model = model
        self.timeout = timeout

    async def models(self):
        try:
            async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
                response = await client.get(f"{self.url}/api/tags")
                response.raise_for_status()
                return [row["name"] for row in response.json()["models"]]
        except (httpx.HTTPError, ValueError, KeyError) as error:
            raise OllamaError(f"Ollama is unavailable at {self.url}: {error}") from error

    async def stream(self, messages, options):
        body = {"model": self.model, "messages": messages, "stream": True, "options": {
            "temperature": options.temperature, "num_predict": options.max_generation_tokens,
            "num_ctx": options.context_length,
        }}
        try:
            async with httpx.AsyncClient(timeout=self.timeout, trust_env=False) as client:
                async with client.stream("POST", f"{self.url}/api/chat", json=body) as response:
                    if response.status_code == 404:
                        raise OllamaError(f"Ollama model missing. Run ollama pull {self.model}.")
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line:
                            continue
                        event = json.loads(line)
                        if event.get("error"):
                            raise OllamaError(event["error"])
                        if token := event.get("message", {}).get("content"):
                            yield token
                        if event.get("done"):
                            return
                    raise OllamaError("Ollama closed the stream before signaling completion.")
        except (httpx.HTTPError, ValueError) as error:
            raise OllamaError(f"Ollama generation failed: {error}") from error

    async def generate(self, messages, options):
        return "".join([token async for token in self.stream(messages, options)])
