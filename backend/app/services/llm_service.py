import json
from openai import OpenAI
from google import genai
from google.genai import types
from app.core.config import settings

# Initialize Gemini client if API key is provided
_gemini_client = None
if settings.GEMINI_API_KEY:
    try:
        _gemini_client = genai.Client(api_key=settings.GEMINI_API_KEY)
    except Exception as e:
        print(f"Failed to initialize Gemini client: {e}")

def _get_groq_client():
    if settings.GROQ_API_KEY:
        return OpenAI(
            base_url="https://api.groq.com/openai/v1",
            api_key=settings.GROQ_API_KEY
        )
    return None

DEFAULT_MAX_OUTPUT_TOKENS = 300


def _call_groq(
    client: OpenAI,
    prompt: str,
    system_instruction: str | None = None,
    response_mime_type: str | None = None,
    response_schema = None,
    temperature: float | None = None,
    max_output_tokens: int | None = None,
) -> str:
    groq_models = [
        "llama-3.3-70b-versatile",
        "llama-3.1-8b-instant",
        "mixtral-8x7b-32768",
    ]
    last_error = None
    for model_name in groq_models:
        try:
            messages = []
            if system_instruction:
                messages.append({"role": "system", "content": system_instruction})
            messages.append({"role": "user", "content": prompt})

            extra_args = {}
            if max_output_tokens is not None:
                extra_args["max_tokens"] = max_output_tokens

            if response_mime_type == "application/json" or response_schema is not None:
                extra_args["response_format"] = {"type": "json_object"}
                if response_schema:
                    fields = getattr(response_schema, "model_fields", {})
                    fields_desc = {k: str(v.annotation) for k, v in fields.items()}
                    json_instruction = (
                        f"\n\nYou MUST respond with a JSON object matching this schema: "
                        f"{json.dumps(fields_desc)}. "
                    )
                    if messages and messages[0]["role"] == "system":
                        messages[0]["content"] += json_instruction
                    else:
                        messages.insert(0, {"role": "system", "content": json_instruction})

            completion = client.chat.completions.create(
                model=model_name,
                messages=messages,
                temperature=temperature if temperature is not None else 0.0,
                **extra_args
            )
            content = completion.choices[0].message.content
            if content:
                text = content.strip()
                if text.startswith("```"):
                    text = text.replace("```json", "").replace("```", "").strip()
                return text
        except Exception as e:
            print(f"Groq error with model {model_name}: {e}")
            last_error = e
            continue

    if last_error:
        raise last_error
    raise RuntimeError("All Groq models failed.")


def _call_gemini(
    client,
    prompt: str,
    system_instruction: str | None = None,
    response_mime_type: str | None = None,
    response_schema = None,
    temperature: float | None = None,
    max_output_tokens: int | None = None,
) -> str:
    config_args = {}
    if system_instruction:
        config_args["system_instruction"] = system_instruction
    if response_mime_type:
        config_args["response_mime_type"] = response_mime_type
    if response_schema:
        config_args["response_schema"] = response_schema
    if temperature is not None:
        config_args["temperature"] = temperature
    if max_output_tokens is not None:
        config_args["max_output_tokens"] = max_output_tokens

    config = types.GenerateContentConfig(**config_args)
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=config
    )
    if response and response.text:
        return response.text.strip()
    raise RuntimeError("Gemini returned empty response.")


def generate_content(
    prompt: str,
    system_instruction: str | None = None,
    response_mime_type: str | None = None,
    response_schema = None,
    temperature: float | None = None,
    max_output_tokens: int | None = DEFAULT_MAX_OUTPUT_TOKENS,
) -> str:
    """
    Generate text content.
    Prioritizes Groq (fast, generous rate limit) when configured, falling back to Gemini.
    Applies configurable output-token limits (default: 300) to keep token consumption efficient.
    """
    # 1. Prioritize Groq if configured
    groq_client = _get_groq_client()
    if groq_client:
        try:
            return _call_groq(
                groq_client,
                prompt=prompt,
                system_instruction=system_instruction,
                response_mime_type=response_mime_type,
                response_schema=response_schema,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
            )
        except Exception as e:
            print(f"Groq primary call failed, attempting Gemini fallback: {e}")

    # 2. Fall back to Gemini if available
    if _gemini_client:
        try:
            return _call_gemini(
                _gemini_client,
                prompt=prompt,
                system_instruction=system_instruction,
                response_mime_type=response_mime_type,
                response_schema=response_schema,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
            )
        except Exception as e:
            print(f"Gemini call failed: {e}")

    # 3. If neither was configured or both failed
    if not groq_client and not _gemini_client:
        raise RuntimeError("Neither Groq nor Gemini API key is configured.")
    raise RuntimeError("Both Groq and Gemini calls failed.")


