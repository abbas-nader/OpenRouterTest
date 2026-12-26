import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from dotenv import load_dotenv
from openai import APIConnectionError, APIStatusError, OpenAI, RateLimitError

BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_REASONING_EFFORTS = [
    "max",
    "xhigh",
    "high",
    "medium",
    "low",
    "minimal",
    "none",
]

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

        reasoning = model_info.get("reasoning") or {}
        supported_efforts = reasoning.get("supported_efforts")

        if supported_efforts:
            print(f"   Reasoning efforts: {', '.join(supported_efforts)}")
        elif "supported_efforts" in reasoning:
            print("   Reasoning efforts: OpenRouter-supported levels")

        print()

    while True:
        selection = input("Enter the number of the model you want to use: ").strip()

        try:
            selected_index = int(selection)

            if 1 <= selected_index <= len(models):
                return models[selected_index - 1]

        except ValueError:
            pass

        print(f"Please enter a number between 1 and {len(models)}.")


def choose_reasoning_effort(model_info):
    reasoning = model_info.get("reasoning")

    if not isinstance(reasoning, dict) or "supported_efforts" not in reasoning:
        print("\nThis model does not expose a selectable reasoning effort.")
        return None

    efforts = reasoning.get("supported_efforts")
    if efforts is None:
        efforts = DEFAULT_REASONING_EFFORTS

    if not efforts:
        print("\nThis model does not provide reasoning effort options.")
        return None

    default_effort = reasoning.get("default_effort")
    mandatory = reasoning.get("mandatory", False)

    print("\nAvailable reasoning effort levels:")
    for index, effort in enumerate(efforts, start=1):
        default_label = " (default)" if effort == default_effort else ""
        print(f"{index}. {effort}{default_label}")

    if mandatory:
        print("Reasoning is required by this model.")

    while True:
        selection = input(
            "Choose reasoning effort"
            + (f" (Enter for {default_effort}): " if default_effort in efforts else ": ")
        ).strip()

        if not selection and default_effort in efforts:
            return default_effort

        try:
            selected_index = int(selection)
            if 1 <= selected_index <= len(efforts):
                return efforts[selected_index - 1]
        except ValueError:
            pass

        print(f"Please enter a number between 1 and {len(efforts)}.")



def choose_input():
    print("\nHow would you like to provide input?")
    print("1. Enter text manually")
    print("2. Select a text file")

    while True:
        choice = input("Choose an option (1 or 2): ").strip()

        if choice == "1":
            prompt = input("\nEnter your prompt: ").strip()
            if not prompt:
                raise SystemExit("Prompt cannot be empty.")
            return prompt

        if choice == "2":
            try:
                import tkinter as tk
                from tkinter import filedialog

                root = tk.Tk()
                root.withdraw()
                root.attributes("-topmost", True)

                file_path = filedialog.askopenfilename(
                    title="Select a file",
                    filetypes=[
                        ("Text files", "*.txt *.md *.csv *.json *.xml *.log"),
                        ("All files", "*.*"),
                    ],
                )

                root.destroy()

            except Exception as error:
                raise SystemExit(f"Could not open the file picker: {error}")

            if not file_path:
                print("No file selected. Try again.")
                continue

            try:
                with open(file_path, "rb") as file:
                    file_content = file.read()

                try:
                    file_text = file_content.decode("utf-8-sig")
                except UnicodeDecodeError:
                    file_text = file_content.decode("cp1256")

            except (OSError, UnicodeDecodeError) as error:
                print(f"Could not read the selected file: {error}")
                continue

            prompt = input(
                "\nEnter instructions for the selected file: "
            ).strip()

            if not prompt:
                raise SystemExit("Prompt cannot be empty.")

            print(f"\nSelected file: {os.path.basename(file_path)}")
            print(f"File size: {len(file_content):,} bytes")

            return (
                f"{prompt}\n\n"
                f"File name: {os.path.basename(file_path)}\n"
                "File content:\n"
                f"{file_text}"
            )

        print("Please enter 1 or 2.")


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

    model_id = selected_model["id"]
    print(f"\nSelected model: {model_id}")

    reasoning_effort = choose_reasoning_effort(selected_model)

    user_prompt = choose_input()

    client = OpenAI(
        base_url=BASE_URL,
        api_key=api_key,
    )

    request_options = {}
    if reasoning_effort:
        request_options["extra_body"] = {
            "reasoning": {
                "effort": reasoning_effort,
            }
        }

    try:
        response = client.chat.completions.create(
            model=model_id,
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
            max_tokens=2000,
            **request_options,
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
