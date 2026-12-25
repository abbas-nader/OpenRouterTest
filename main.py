import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from dotenv import load_dotenv
from openai import APIConnectionError, APIStatusError, OpenAI, RateLimitError

BASE_URL = "https://openrouter.ai/api/v1"

load_dotenv()

api_key = os.getenv("OPENROUTER_API_KEY")

if not api_key:
    raise SystemExit("OPENROUTER_API_KEY is not set. Add it to your .env file.")


def get_models(search_term=""):
    params = {
        "sort": "pricing-low-to-high",
        "limit": 30,
    }

    if search_term:
        params["q"] = search_term

    request = Request(
        f"{BASE_URL}/models?{urlencode(params)}",
        headers={"Authorization": f"Bearer {api_key}"},
    )

    with urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))["data"]


def price_per_million(value):
    if value is None:
        return "N/A"

    try:
        return f"${float(value) * 1_000_000:.4f}"
    except (TypeError, ValueError):
        return "N/A"


def choose_model(models):
    if not models:
        raise SystemExit("No models were found. Try another search term.")

    print("\nAvailable text models (up to 30 results):\n")

    for index, model_info in enumerate(models, start=1):
        pricing = model_info.get("pricing") or {}
        input_price = price_per_million(pricing.get("prompt"))
        output_price = price_per_million(pricing.get("completion"))
        context_length = model_info.get("context_length", "Unknown")

        print(f"{index}. {model_info.get('name', model_info['id'])}")
        print(f"   ID: {model_info['id']}")
        print(
            f"   Input: {input_price} / 1M tokens | "
            f"Output: {output_price} / 1M tokens"
        )
        print(f"   Context: {context_length}")
        print()

    while True:
        selection = input("Enter the number of the model you want to use: ").strip()

        try:
            selected_index = int(selection)

            if 1 <= selected_index <= len(models):
                return models[selected_index - 1]["id"]

        except ValueError:
            pass

        print(f"Please enter a number between 1 and {len(models)}.")


def main():
    search_term = input(
        "Search models by name (press Enter to see the lowest-priced models): "
    ).strip()

    try:
        models = get_models(search_term)
        selected_model = choose_model(models)

    except HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        raise SystemExit(f"Could not load models (HTTP {error.code}): {details}")

    except URLError as error:
        raise SystemExit(f"Could not connect to OpenRouter: {error.reason}")

    except (KeyError, json.JSONDecodeError) as error:
        raise SystemExit(f"Unexpected response from OpenRouter: {error}")

    print(f"\nSelected model: {selected_model}")

    user_prompt = input("\nEnter your prompt: ").strip()

    if not user_prompt:
        raise SystemExit("Prompt cannot be empty.")

    client = OpenAI(
        base_url=BASE_URL,
        api_key=api_key,
    )

    try:
        response = client.chat.completions.create(
            model=selected_model,
            messages=[
                {
                    "role": "system",
                    "content": "You are a helpful assistant.",
                },
                {
                    "role": "user",
                    "content": user_prompt,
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
        print("Rate limit reached. Check the model limits and your account credits.")

    except APIConnectionError:
        print("Could not connect to OpenRouter. Check your internet connection.")

    except APIStatusError as error:
        print(f"OpenRouter returned HTTP {error.status_code}: {error.message}")


if __name__ == "__main__":
    main()
