# OpenRouterTest

A small Python project for testing the OpenRouter API.

## Requirements

- Python 3.10+
- An OpenRouter API key

## Setup on Windows

Create and activate a virtual environment:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```powershell
pip install -r requirements.txt
```

Create your local environment file:

```powershell
Copy-Item .env.example .env
```

Open `.env` and replace the placeholder with your own API key. Keep this file private; it is excluded from Git.

## Run

```powershell
python main.py
```

The script sends a short test prompt, prints the model response, and displays token usage when provided by the API.

## Model

The default model is `openai/gpt-4o-mini`. You can change `OPENROUTER_MODEL` in your local `.env` file to another model ID supported by OpenRouter.

## Security

Never commit your real API key or share it in screenshots, source code, or public messages.
