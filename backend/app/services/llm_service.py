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

def generate_content(
    prompt: str,
    system_instruction: str | None = None,
    response_mime_type: str | None = None,
    response_schema = None,
    temperature: float | None = None
) -> str:
    """
    Generate text content, falling back to Groq if Gemini fails or is unavailable.
    """
    # 1. Try Gemini
    if _gemini_client:
        try:
            config_args = {}
            if system_instruction:
                config_args["system_instruction"] = system_instruction
            if response_mime_type:
                config_args["response_mime_type"] = response_mime_type
            if response_schema:
                config_args["response_schema"] = response_schema
            if temperature is not None:
                config_args["temperature"] = temperature

            config = types.GenerateContentConfig(**config_args)

            response = _gemini_client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt,
                config=config
            )
            if response and response.text:
                return response.text.strip()
        except Exception as e:
            print(f"Gemini API error, attempting Groq fallback: {e}")

    # 2. Try Groq Fallback
    groq_client = _get_groq_client()
    if groq_client:
        groq_models = [
            "groq/compound-mini",
            "openai/gpt-oss-20b",
            "qwen/qwen3.8-27b",
            "groq/compound"
        ]
        last_error = None
        for model_name in groq_models:
            try:
                messages = []
                if system_instruction:
                    messages.append({"role": "system", "content": system_instruction})
                messages.append({"role": "user", "content": prompt})

                extra_args = {}
                if response_mime_type == "application/json" or response_schema is not None:
                    extra_args["response_format"] = {"type": "json_object"}
                    if response_schema:
                        fields = getattr(response_schema, "model_fields", {})
                        fields_desc = {k: str(v.annotation) for k, v in fields.items()}
                        json_instruction = (
                            f"\n\nYou MUST respond with a JSON object matching this schema: "
                            f"{json.dumps(fields_desc)}. "
                        )
                        if messages[0]["role"] == "system":
                            messages[0]["content"] += json_instruction
                        else:
                            messages.insert(0, {"role": "system", "content": json_instruction})

                completion = groq_client.chat.completions.create(
                    model=model_name,
                    messages=messages,
                    temperature=temperature if temperature is not None else 0.0,
                    **extra_args
                )
                content = completion.choices[0].message.content
                if content:
                    text = content.strip()
                    if text.startswith("```"):
                        text = text.replace("```json", "")
                        text = text.replace("```", "")
                        text = text.strip()
                    return text
            except Exception as e:
                print(f"Groq error with model {model_name}: {e}")
                last_error = e
                continue

        if last_error:
            raise last_error

    raise RuntimeError("Both Gemini and Groq fallback are unavailable or failed.")

