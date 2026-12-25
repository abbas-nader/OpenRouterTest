# OpenRouterTest

A small Python project for testing the OpenRouter API with interactive model selection.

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

Open `.env` and add your OpenRouter API key:

```env
OPENROUTER_API_KEY=your_api_key_here
```

Keep this file private; it is excluded from Git.

## Run

```powershell
python main.py
```

The program asks for an optional model search term. Press Enter to see up to 30 of the lowest-priced text models, or type a name such as a model provider or family to search.

For each result, the program displays the model ID, input/output price per million tokens, and context length. Enter the number beside a model to select it. The program then sends a short test prompt and displays token usage when provided by the API.

The model list is retrieved from OpenRouter each time the program starts, so model availability and prices can change.

## Security

Never commit your real API key or share it in screenshots, source code, or public messages.
