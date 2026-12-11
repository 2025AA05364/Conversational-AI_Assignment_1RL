"""Live model clients for the assignment benchmark."""

import os
import time


def _retry(fn, max_attempts=6, base_delay=10):
    """Retry fn with exponential backoff on rate-limit / server errors."""
    for attempt in range(max_attempts):
        try:
            return fn()
        except Exception as exc:
            name = type(exc).__name__
            msg  = str(exc).lower()
            is_rate = (name in ("RateLimitError", "ResourceExhausted")
                       or "429" in msg or "rate" in msg or "quota" in msg
                       or "overloaded" in msg or "503" in msg)
            if is_rate and attempt < max_attempts - 1:
                delay = base_delay * (2 ** attempt)
                time.sleep(delay)
            else:
                raise


def provider_call(provider, model):
    """Create a client once per session. Require provider-reported usage."""
    if provider == "gemini":
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

        def call(messages):
            contents = [
                types.Content(role="model" if m["role"] == "assistant" else "user",
                              parts=[types.Part(text=m["content"])])
                for m in messages[1:]
            ]
            def _do():
                response = client.models.generate_content(
                    model=model, contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=messages[0]["content"], temperature=0,
                    ),
                )
                usage = response.usage_metadata
                return (response.text or "", usage.prompt_token_count,
                        (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0))
            return _retry(_do)

        return call

    from openai import OpenAI

    client = OpenAI(api_key=os.environ["GROQ_API_KEY"],
                    base_url="https://api.groq.com/openai/v1", max_retries=0)

    def call(messages):
        def _do():
            response = client.chat.completions.create(
                model=model, messages=messages, temperature=0,
            )
            return (response.choices[0].message.content or "",
                    response.usage.prompt_tokens, response.usage.completion_tokens)
        return _retry(_do)

    return call
