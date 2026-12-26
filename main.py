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
    file_path = None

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

            print(f"Selected file: {os.path.basename(file_path)}")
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

    return prompt, file_text, file_path



def create_completion(client, model_id, messages, request_options):
    return client.chat.completions.create(
        model=model_id,
        messages=messages,
        **request_options,
    )


def parse_classification_json(content):
    text = content.strip()

    if text.startswith("```"):
        text = text.split("\n", 1)[1]
        if text.endswith("```"):
            text = text[:-3].strip()

    first_brace = text.find("{")
    last_brace = text.rfind("}")
    if first_brace < 0 or last_brace < first_brace:
        raise ValueError("The model response does not contain a JSON object.")

    data = json.loads(text[first_brace:last_brace + 1])
    groups = ("WHITELIST", "BLACKLIST", "REVIEWLIST")

    for group in groups:
        if group not in data or not isinstance(data[group], list):
            raise ValueError(f"Missing or invalid {group} array in model response.")
        if any(not isinstance(category, str) or not category.strip() for category in data[group]):
            raise ValueError(f"{group} contains an empty or invalid category.")

    extra_groups = set(data) - set(groups)
    if extra_groups:
        raise ValueError(f"Unexpected groups in model response: {', '.join(extra_groups)}")

    return data


def classify_file(client, model_id, prompt, file_text, file_path, request_options):
    lines = file_text.splitlines()
    if not lines:
        raise SystemExit("The selected file is empty.")

    chunk_size = 120
    source_dir = os.path.dirname(os.path.abspath(file_path))
    source_name = os.path.splitext(os.path.basename(file_path))[0]
    output_path = os.path.join(source_dir, "classification_result.md")
    group_paths = {
        "WHITELIST": os.path.join(source_dir, "WHITELIST.txt"),
        "BLACKLIST": os.path.join(source_dir, "BLACKLIST.txt"),
        "REVIEWLIST": os.path.join(source_dir, "REVIEWLIST.txt"),
    }

    total_chunks = (len(lines) + chunk_size - 1) // chunk_size
    total_usage = {"prompt": 0, "completion": 0, "total": 0}
    totals = {group: 0 for group in group_paths}

    for path in [output_path, *group_paths.values()]:
        with open(path, "w", encoding="utf-8") as output_file:
            output_file.write("")

    with open(output_path, "w", encoding="utf-8") as output_file:
        output_file.write("# Classification Results\n\n")
        output_file.write(f"- Source file: {os.path.basename(file_path)}\n")
        output_file.write(f"- Total input lines: {len(lines)}\n")
        output_file.write(f"- Chunk size: {chunk_size} lines\n")
        output_file.write(f"- Total chunks: {total_chunks}\n")

    print(f"\nProcessing {len(lines):,} lines in {total_chunks} chunks.")
    print(f"Text lists will be saved beside the source file in: {source_dir}")

    for chunk_index in range(total_chunks):
        start = chunk_index * chunk_size
        end = min(start + chunk_size, len(lines))
        chunk_text = "\n".join(lines[start:end])

        chunk_prompt = (
            f"{prompt}\n\n"
            "Return ONLY one valid JSON object with exactly these three keys: "
            "WHITELIST, BLACKLIST, REVIEWLIST. Each value must be an array of category-name "
            "strings. Do not include counts, reasons, Markdown, code fences, or explanations. "
            "Preserve category names exactly, preserve duplicates, and put every input category "
            "in exactly one array. Do not add or omit categories.\n\n"
            f"Chunk {chunk_index + 1} of {total_chunks} "
            f"(source lines {start + 1}-{end}):\n"
            "----- BEGIN CHUNK -----\n"
            f"{chunk_text}\n"
            "----- END CHUNK -----"
        )

        print(f"\nProcessing chunk {chunk_index + 1}/{total_chunks} (lines {start + 1}-{end})...")
        response = None
        parsed = None
        last_error = None

        for attempt in range(1, 4):
            try:
                response = create_completion(
                    client,
                    model_id,
                    [
                        {
                            "role": "system",
                            "content": "You are a precise data classification assistant. Return valid JSON only, following the requested schema exactly.",
                        },
                        {"role": "user", "content": chunk_prompt},
                    ],
                    request_options,
                )
                content = response.choices[0].message.content or ""
                parsed = parse_classification_json(content)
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
            except (ValueError, json.JSONDecodeError) as error:
                last_error = error
                if attempt == 3:
                    raise SystemExit(
                        f"Could not parse chunk {chunk_index + 1} after 3 attempts: {last_error}"
                    )
                print(f"Invalid model output. Retrying chunk ({attempt}/2)...")

        content = response.choices[0].message.content or ""
        with open(output_path, "a", encoding="utf-8") as output_file:
            output_file.write(
                f"\n\n---\n\n## Chunk {chunk_index + 1} "
                f"(lines {start + 1}-{end})\n\n"
            )
            output_file.write(content)
            output_file.write("\n")

        for group, categories in parsed.items():
            with open(group_paths[group], "a", encoding="utf-8") as output_file:
                for category in categories:
                    output_file.write(category + "\n")
            totals[group] += len(categories)

        if response.usage:
            total_usage["prompt"] += response.usage.prompt_tokens or 0
            total_usage["completion"] += response.usage.completion_tokens or 0
            total_usage["total"] += response.usage.total_tokens or 0

        classified_count = sum(len(categories) for categories in parsed.values())
        print(
            f"Chunk {chunk_index + 1}/{total_chunks} saved "
            f"({classified_count} categories)."
        )

    print("\nAll chunks processed.")
    print(f"Raw results: {output_path}")
    print("\nGenerated text files:")
    for group, path in group_paths.items():
        print(f"{group}: {path} ({totals[group]} categories)")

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
