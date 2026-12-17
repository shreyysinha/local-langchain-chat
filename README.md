# Local AI Chat

A small, locally hosted chat webpage backed by the Groq chat model used in this project. The web server runs on your computer; prompts are sent to Groq's API to generate answers.

## Features

- Ask questions in a browser and continue the conversation with recent context.
- Uses the `openai/gpt-oss-120b` model through LangChain's `ChatGroq` integration.
- Requests concise, plain-text answers by default.
- Removes common Markdown heading and emphasis markers from model responses.
- Keeps the Groq API key on the server, not in browser JavaScript.
- Binds to `127.0.0.1`, so the web server is available only from this computer.

## Requirements

- Python 3.10 or newer.
- A Groq API key.

The minimal `requirements.txt` includes the packages needed to run this chat app: `langchain-core`, `langchain-groq`, and `python-dotenv`.

## Setup

From this directory, create and activate a virtual environment if you do not already have one:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Copy `.env.example` to `.env` in this directory and add your Groq API key:

```text
GROQ_API_KEY=your_groq_api_key
```

Do not commit or share `.env`; it is excluded by `.gitignore`.

## Run

From this directory, start the server:

```powershell
.\venv\Scripts\python.exe web_chat.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser. Stop the server with `Ctrl+C` in the terminal where it is running.

## Architecture

```text
Browser
  |
  | GET /              serves web_chat.html
  | POST /api/chat     sends recent conversation as JSON
  v
web_chat.py
  |
  | validates messages and adds concise-answer instructions
  v
LangChain ChatGroq
  |
  | HTTPS request (prompt and conversation)
  v
Groq API: openai/gpt-oss-120b
  |
  | model answer
  v
Browser displays the answer
```

### Main files

- `web_chat.html` — chat interface, styling, and browser-side conversation history.
- `web_chat.py` — local HTTP server, input validation, and Groq model requests.
- `requirements.txt` — Python packages for this project and its examples.
- `.env` — local Groq API key; ignored by Git.

The browser keeps conversation history in memory and sends it with each question. Reloading the page or choosing **New chat** clears that history. The server accepts at most 20 messages per request and limits message size.

## API

- `GET /` — serves the chat page.
- `POST /api/chat` — accepts a JSON object with a `messages` array:

```json
{
  "messages": [
    { "role": "user", "content": "What is LangChain?" }
  ]
}
```

Successful requests return:

```json
{
  "answer": "LangChain is a framework for building applications with language models."
}
```

Invalid input returns a 4xx response. Missing API-key configuration returns 503; Groq request failures return 502 and are logged in the server terminal.

## Troubleshooting

- **Missing API key:** confirm `.env` is in this directory, contains `GROQ_API_KEY=...`, and restart the server.
- **Port already in use:** stop the other server using port 8000, or change the port in `web_chat.py`.
- **Missing Python packages:** activate the project virtual environment and run `python -m pip install -r requirements.txt`.

## Data and privacy

The webpage is served locally, but each prompt and its recent conversation context are sent to Groq's API. The API key remains on the server and is not included in browser requests.
