import json
import os
import time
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



def settings_path():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "settings.json")


def load_settings():
    path = settings_path()
    if not os.path.exists(path):
        return None

    try:
        with open(path, "r", encoding="utf-8") as file:
            settings = json.load(file)

        if not settings.get("model_id") or not isinstance(settings.get("model_info"), dict):
            return None

        return settings
    except (OSError, json.JSONDecodeError):
        print("Could not read settings.json. You will need to configure the app again.")
        return None


def save_settings(model_info, reasoning_effort):
    settings = {
        "model_id": model_info["id"],
        "model_info": model_info,
        "reasoning_effort": reasoning_effort,
    }

    with open(settings_path(), "w", encoding="utf-8") as file:
        json.dump(settings, file, ensure_ascii=False, indent=2)


def select_model():
    search_term = input(
        "Search models by name (press Enter to see the lowest-priced models): "
    ).strip()
    models = get_models(search_term)
    return choose_model(models)


def configure_settings(settings):
    if settings is None:
        print("\nFirst-time setup")
        selected_model = select_model()
        reasoning_effort = choose_reasoning_effort(selected_model)
        save_settings(selected_model, reasoning_effort)
        return {
            "model_id": selected_model["id"],
            "model_info": selected_model,
            "reasoning_effort": reasoning_effort,
        }

    while True:
        print("\nCurrent settings:")
        print(f"Model: {settings['model_id']}")
        print(f"Reasoning effort: {settings.get('reasoning_effort') or 'Not set'}")
        print("\n1. Continue with current settings")
        print("2. Change model")
        print("3. Change reasoning effort")
        print("4. Change both")

        choice = input("Choose an option (1-4): ").strip()

        if choice == "1":
            return settings

        if choice == "2":
            selected_model = select_model()
            reasoning_effort = choose_reasoning_effort(selected_model)
            save_settings(selected_model, reasoning_effort)
            settings = {
                "model_id": selected_model["id"],
                "model_info": selected_model,
                "reasoning_effort": reasoning_effort,
            }
            print("Model and its reasoning setting have been saved.")
            continue

        if choice == "3":
            reasoning_effort = choose_reasoning_effort(settings["model_info"])
            settings["reasoning_effort"] = reasoning_effort
            save_settings(settings["model_info"], reasoning_effort)
            print("Reasoning effort has been saved.")
            continue

        if choice == "4":
            selected_model = select_model()
            reasoning_effort = choose_reasoning_effort(selected_model)
            save_settings(selected_model, reasoning_effort)
            settings = {
                "model_id": selected_model["id"],
                "model_info": selected_model,
                "reasoning_effort": reasoning_effort,
            }
            print("Model and reasoning effort have been saved.")
            continue

        print("Please enter a number between 1 and 4.")


def ask_yes_no(question):
    while True:
        answer = input(question).strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please answer y or n.")


def choose_input():
    file_text = None
    file_name = None

    if ask_yes_no("\nDo you have a file to provide? (y/n): "):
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

        if file_path:
            try:
                with open(file_path, "rb") as file:
                    file_content = file.read()

                try:
                    file_text = file_content.decode("utf-8-sig")
                except UnicodeDecodeError:
                    file_text = file_content.decode("cp1256")

            except (OSError, UnicodeDecodeError) as error:
                raise SystemExit(f"Could not read the selected file: {error}")

            file_name = os.path.basename(file_path)
            print(f"Selected file: {file_name}")
            print(f"File size: {len(file_content):,} bytes")
        else:
            print("No file selected. Continuing with prompt only.")

    print("\nEnter your prompt. Finish by entering END on a separate line:")
    prompt_lines = []

    while True:
        try:
            line = input()
        except EOFError:
            break

        if line.strip() == "END":
            break

        prompt_lines.append(line)

    prompt = "\n".join(prompt_lines).strip()
    if not prompt:
        raise SystemExit("Prompt cannot be empty.")

    if file_text is None:
        return prompt, None, None

    return prompt, file_text, file_name



def create_completion(client, model_id, messages, request_options):
    return client.chat.completions.create(
        model=model_id,
        messages=messages,
        **request_options,
    )


def classify_file(client, model_id, prompt, file_text, file_name, request_options):
    lines = file_text.splitlines()
    if not lines:
        raise SystemExit("The selected file is empty.")

    chunk_size = 120
    output_path = os.path.join(
        os.path.dirname(os.path.abspath(file_name)) if os.path.dirname(file_name) else os.getcwd(),
        "classification_result.md",
    )

    total_chunks = (len(lines) + chunk_size - 1) // chunk_size
    total_usage = {"prompt": 0, "completion": 0, "total": 0}

    with open(output_path, "w", encoding="utf-8") as output_file:
        output_file.write("# Classification Results\n\n")
        output_file.write(f"- Source file: {file_name}\n")
        output_file.write(f"- Total input lines: {len(lines)}\n")
        output_file.write(f"- Chunk size: {chunk_size} lines\n")
        output_file.write(f"- Total chunks: {total_chunks}\n")

    print(f"\nProcessing {len(lines):,} lines in {total_chunks} chunks.")
    print(f"Results will be saved to: {output_path}")

    for chunk_index in range(total_chunks):
        start = chunk_index * chunk_size
        end = min(start + chunk_size, len(lines))
        chunk_text = "\n".join(lines[start:end])

        chunk_prompt = (
            f"{prompt}\n\n"
            "IMPORTANT: Classify ONLY the categories in the current chunk below. "
            "Preserve every category name and its count exactly. Do not omit duplicates. "
            "Place every input entry in exactly one requested group. "
            "Report totals for this chunk only, and verify that the number of classified "
            "entries equals the number of input entries in this chunk. "
            "Do not claim that this is the complete source file.\n\n"
            f"Chunk {chunk_index + 1} of {total_chunks} "
            f"(source lines {start + 1}-{end}):\n"
            "----- BEGIN CHUNK -----\n"
            f"{chunk_text}\n"
            "----- END CHUNK -----"
        )

        print(f"\nProcessing chunk {chunk_index + 1}/{total_chunks} (lines {start + 1}-{end})...")
        response = None

        for attempt in range(1, 4):
            try:
                response = create_completion(
                    client,
                    model_id,
                    [
                        {"role": "system", "content": "You are a precise data classification assistant. Follow the user's classification rules exactly."},
                        {"role": "user", "content": chunk_prompt},
                    ],
                    request_options,
                )
                break
            except (APIConnectionError, RateLimitError):
                if attempt == 3:
                    raise
                wait_seconds = attempt * 5
                print(f"Request failed. Retrying in {wait_seconds} seconds ({attempt}/2)...")
                time.sleep(wait_seconds)
            except APIStatusError as error:
                if error.status_code < 500 or attempt == 3:
                    raise
                wait_seconds = attempt * 5
                print(f"Server error. Retrying in {wait_seconds} seconds ({attempt}/2)...")
                time.sleep(wait_seconds)

        content = response.choices[0].message.content or ""
        with open(output_path, "a", encoding="utf-8") as output_file:
            output_file.write(f"\n\n---\n\n## Chunk {chunk_index + 1} (lines {start + 1}-{end})\n\n")
            output_file.write(content)
            output_file.write("\n")

        if response.usage:
            total_usage["prompt"] += response.usage.prompt_tokens or 0
            total_usage["completion"] += response.usage.completion_tokens or 0
            total_usage["total"] += response.usage.total_tokens or 0

        print(f"Chunk {chunk_index + 1}/{total_chunks} saved.")

    print("\nAll chunks processed.")
    print(f"Full result: {output_path}")
    print("\nCombined token usage:")
    print(f"Prompt tokens: {total_usage['prompt']}")
    print(f"Completion tokens: {total_usage['completion']}")
    print(f"Total tokens: {total_usage['total']}")



def main():
    settings = load_settings()

    try:
        settings = configure_settings(settings)
    except HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        raise SystemExit(f"Could not load models (HTTP {error.code}): {details}")
    except URLError as error:
        raise SystemExit(f"Could not connect to OpenRouter: {error.reason}")
    except (KeyError, json.JSONDecodeError) as error:
        raise SystemExit(f"Unexpected response from OpenRouter: {error}")

    model_id = settings["model_id"]
    reasoning_effort = settings.get("reasoning_effort")
    print(f"\nUsing model: {model_id}")
    print(f"Reasoning effort: {reasoning_effort or 'Not set'}")

    user_prompt, file_text, file_name = choose_input()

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
        if file_text is not None:
            classify_file(
                client,
                model_id,
                user_prompt,
                file_text,
                file_name,
                request_options,
            )
        else:
            response = create_completion(
                client,
                model_id,
                [{"role": "system", "content": "You are a helpful assistant."},
                 {"role": "user", "content": user_prompt}],
                request_options,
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
