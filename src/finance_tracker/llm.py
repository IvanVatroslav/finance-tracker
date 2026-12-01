"""One door to the models on the Gemini Enterprise Agent Platform (formerly Vertex AI), EU only
(SPEC D5). Two transports behind the same call:

  claude-*   Anthropic SDK AnthropicVertex; region default "eu" (multi-region). The project needs
             partner-model quota before any claude-* call succeeds (429 until then).
  gemini-*   REST generateContent with ADC; region default "europe-west1".

generate(project, Prompt, ModelOptions) returns the text of the answer; with a JSON schema the
answer is guaranteed to be JSON that fits it. Cheap models only in this project (owner,
2026-09-21): Gemini 2.5 Flash or Claude Haiku 4.5. Callers log counts, never the payloads.
"""

from __future__ import annotations

import json
from dataclasses import dataclass


@dataclass(frozen=True)
class Prompt:
    """What the model reads; with a JSON `schema` the answer is JSON that fits it."""

    system: str
    user: str
    schema: dict | None = None


@dataclass(frozen=True)
class ModelOptions:
    """thinking_budget: Gemini 2.5 reasoning tokens, which count against max_tokens; 0 turns it
    off (classification needs none). Claude Haiku 4.5 has no adaptive thinking; ignored there.
    timeout: seconds; batch jobs wait long, a question asked in the app does not."""

    model: str
    region: str | None = None
    max_tokens: int = 8000
    temperature: float = 0.0
    thinking_budget: int = 0
    timeout: float = 180


@dataclass(frozen=True)
class Authorship:
    """The model and prompt version behind a stored answer, stored next to it."""

    model: str
    prompt_version: str


def default_region(model: str) -> str:
    return "eu" if model.startswith("claude") else "europe-west1"


def generate(project: str, prompt: Prompt, options: ModelOptions) -> str:
    region = options.region or default_region(options.model)
    if options.model.startswith("claude"):
        return _claude(project, region, prompt, options)
    return _gemini(project, region, prompt, options)


def _claude(project: str, region: str, prompt: Prompt, options: ModelOptions) -> str:
    from anthropic import AnthropicVertex

    client = AnthropicVertex(project_id=project, region=region)
    kwargs = {}
    if prompt.schema:
        kwargs["output_config"] = {"format": {"type": "json_schema", "schema": prompt.schema}}
    # anthropic >= 1.7 dropped `temperature` from Messages.create (the Claude 5 family samples
    # at its own setting); options.temperature stays for Gemini
    response = client.messages.create(
        model=options.model,
        max_tokens=options.max_tokens,
        system=prompt.system,
        messages=[{"role": "user", "content": prompt.user}],
        timeout=options.timeout,
        **kwargs,
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("model refused the request")
    return "".join(block.text for block in response.content if block.type == "text")


def _gemini(project: str, region: str, prompt: Prompt, options: ModelOptions) -> str:
    import google.auth
    import google.auth.transport.requests
    import httpx

    credentials, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    credentials.refresh(google.auth.transport.requests.Request())
    host = (
        "aiplatform.googleapis.com" if region == "global" else f"{region}-aiplatform.googleapis.com"
    )
    url = (
        f"https://{host}/v1/projects/{project}/locations/{region}"
        f"/publishers/google/models/{options.model}:generateContent"
    )
    config: dict = {
        "temperature": options.temperature,
        "maxOutputTokens": options.max_tokens,
        "thinkingConfig": {"thinkingBudget": options.thinking_budget},
    }
    if prompt.schema:
        config["responseMimeType"] = "application/json"
        config["responseSchema"] = gemini_schema(prompt.schema)
    body = {
        "systemInstruction": {"parts": [{"text": prompt.system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt.user}]}],
        "generationConfig": config,
    }
    response = httpx.post(
        url,
        headers={"Authorization": f"Bearer {credentials.token}"},
        json=body,
        timeout=options.timeout,
    )
    response.raise_for_status()
    candidate = response.json()["candidates"][0]
    # a truncated answer must never be stored: MAX_TOKENS is an error, not a result
    if candidate.get("finishReason") not in (None, "STOP"):
        raise RuntimeError(f"model stopped with {candidate.get('finishReason')}")
    return "".join(part.get("text", "") for part in candidate["content"]["parts"])


def gemini_schema(schema: dict) -> dict:
    """Gemini's OpenAPI subset: no additionalProperties, upper-case types."""
    out = {}
    for k, v in schema.items():
        if k == "additionalProperties":
            continue
        if k == "type":
            out[k] = v.upper()
        elif k == "properties":
            out[k] = {
                property_name: gemini_schema(property_schema)
                for property_name, property_schema in v.items()
            }
        elif k == "items":
            out[k] = gemini_schema(v)
        else:
            out[k] = v
    return out


def parse_json(text: str) -> dict:
    """Tolerant of a ```json fence some models add around structured output."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else cleaned[3:]
        cleaned = cleaned.rsplit("```", 1)[0]
    return json.loads(cleaned)
