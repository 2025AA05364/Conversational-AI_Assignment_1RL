"""Live model clients for the assignment benchmark."""

import os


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
            response = client.models.generate_content(
                model=model, contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=messages[0]["content"], temperature=0,
                ),
            )
            usage = response.usage_metadata
            return (response.text or "", usage.prompt_token_count,
                    (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0))

        return call

    from openai import OpenAI

    client = OpenAI(api_key=os.environ["GROQ_API_KEY"],
                    base_url="https://api.groq.com/openai/v1", max_retries=0)

    def call(messages):
        response = client.chat.completions.create(
            model=model, messages=messages, temperature=0,
        )
        return (response.choices[0].message.content or "",
                response.usage.prompt_tokens, response.usage.completion_tokens)

    return call
