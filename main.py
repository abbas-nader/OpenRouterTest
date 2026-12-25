import os

from dotenv import load_dotenv
from openai import APIConnectionError, APIStatusError, OpenAI, RateLimitError

load_dotenv()

api_key = os.getenv("OPENROUTER_API_KEY")
model = os.getenv("OPENROUTER_MODEL", "openai/gpt-4o-mini")

if not api_key:
    raise SystemExit("OPENROUTER_API_KEY is not set. Add it to your .env file.")

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=api_key,
)

try:
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": "You are a helpful assistant."},
            {
                "role": "user",
                "content": "Explain what an API is in two short sentences.",
            },
        ],
        max_tokens=150,
    )

    print("\nResponse:")
    print(response.choices[0].message.content)

    if response.usage:
        print("\nToken usage:")
        print(f"Prompt tokens: {response.usage.prompt_tokens}")
        print(f"Completion tokens: {response.usage.completion_tokens}")
        print(f"Total tokens: {response.usage.total_tokens}")

except RateLimitError:
    print("Rate limit reached. Check your model limits and account credits.")
except APIConnectionError:
    print("Could not connect to OpenRouter. Check your internet connection.")
except APIStatusError as error:
    print(f"OpenRouter returned HTTP {error.status_code}: {error.message}")
