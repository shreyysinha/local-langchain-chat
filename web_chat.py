import json
import logging
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from dotenv import load_dotenv
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_groq import ChatGroq


PROJECT_DIR = Path(__file__).resolve().parent
MODEL_NAME = "openai/gpt-oss-120b"
SYSTEM_PROMPT = (
    "You are a helpful assistant. Answer clearly, accurately, and directly. Be concise by default: "
    "use a few short sentences, or a short numbered list when useful. Write in plain text, not Markdown. "
    "Do not use heading marks, bold or italic markers, tables, hashtags, or decorative symbols unless "
    "requested. Avoid long introductions, repeated caveats, and sign-offs. If an answer depends on live "
    "information you cannot verify, say so briefly and do not guess; offer one practical next step. "
    "Follow the user's requested level of detail."
)
MAX_REQUEST_SIZE = 64 * 1024
MAX_MESSAGES = 20
MAX_MESSAGE_LENGTH = 6000
logger = logging.getLogger(__name__)

load_dotenv(PROJECT_DIR / ".env")

def remove_markdown_formatting(text: str) -> str:
    text = re.sub(r"```[^\n]*\n?(.*?)```", r"\1", text, flags=re.DOTALL)
    text = re.sub(r"(?m)^\s{0,3}#{1,6}\s*", "", text)
    text = re.sub(r"(?m)^\s*[-+*]\s+", "• ", text)
    text = re.sub(r"(?m)^\s*(?:[-*_]\s*){3,}$", "", text)
    text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", text)
    text = re.sub(r"(\*\*|__)(.+?)\1", r"\2", text, flags=re.DOTALL)
    text = re.sub(r"(?<!\w)([*_])(.+?)\1(?!\w)", r"\2", text, flags=re.DOTALL)
    text = re.sub(r"~~(.+?)~~", r"\1", text, flags=re.DOTALL)
    return text.replace("`", "").strip()


def parse_messages(payload: Any) -> list[HumanMessage | AIMessage]:
    if not isinstance(payload, dict) or not isinstance(payload.get("messages"), list):
        raise ValueError("Request must include a messages list.")

    raw_messages = payload["messages"]
    if not raw_messages or len(raw_messages) > MAX_MESSAGES:
        raise ValueError(f"Send between 1 and {MAX_MESSAGES} messages.")

    messages: list[HumanMessage | AIMessage] = []
    for item in raw_messages:
        if not isinstance(item, dict):
            raise ValueError("Each message must include a role and content.")
        role = item.get("role")
        content = item.get("content")
        if role not in ("user", "assistant") or not isinstance(content, str):
            raise ValueError("Messages must have a user or assistant role and text content.")
        if not content.strip() or len(content) > MAX_MESSAGE_LENGTH:
            raise ValueError(f"Each message must be non-empty and no longer than {MAX_MESSAGE_LENGTH} characters.")

        message_type = HumanMessage if role == "user" else AIMessage
        messages.append(message_type(content=content))

    if not isinstance(raw_messages[-1], dict) or raw_messages[-1].get("role") != "user":
        raise ValueError("The last message must be from you.")
    return messages


class ChatHandler(BaseHTTPRequestHandler):
    def _send_json(self, status: int, payload: dict[str, str]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if urlparse(self.path).path not in ("/", "/index.html"):
            self.send_error(404, "Not found")
            return

        page = (PROJECT_DIR / "web_chat.html").read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(page)

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/api/chat":
            self._send_json(404, {"error": "Not found."})
            return
        if self.headers.get_content_type() != "application/json":
            self._send_json(415, {"error": "Send the question as JSON."})
            return

        try:
            content_length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self._send_json(400, {"error": "A valid Content-Length header is required."})
            return
        if content_length <= 0 or content_length > MAX_REQUEST_SIZE:
            self._send_json(413, {"error": "The request is empty or too large."})
            return

        try:
            payload = json.loads(self.rfile.read(content_length))
            messages = parse_messages(payload)
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
            self._send_json(400, {"error": str(exc)})
            return

        if not os.environ.get("GROQ_API_KEY"):
            self._send_json(
                503,
                {"error": "Add GROQ_API_KEY=your_key to the .env file in this folder, then restart the server."},
            )
            return

        try:
            response = ChatGroq(model=MODEL_NAME, temperature=0).invoke(
                [SystemMessage(content=SYSTEM_PROMPT), *messages]
            )
        except Exception as exc:
            logger.exception("Groq model request failed")
            self._send_json(502, {"error": f"Model request failed: {exc}"})
            return

        content = response.content
        if isinstance(content, str):
            answer = content
        elif isinstance(content, list):
            answer = "\n".join(
                block["text"]
                for block in content
                if isinstance(block, dict) and isinstance(block.get("text"), str)
            )
        else:
            answer = str(content)
        answer = remove_markdown_formatting(answer)
        if not answer.strip():
            self._send_json(502, {"error": "The model returned an empty response."})
            return

        self._send_json(200, {"answer": answer})

    def log_message(self, format: str, *args: Any) -> None:
        logger.info("%s - %s", self.address_string(), format % args)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    server = ThreadingHTTPServer(("127.0.0.1", 8000), ChatHandler)
    print("Local AI chat is running at http://127.0.0.1:8000")
    print("Press Ctrl+C to stop the server.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping local AI chat.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
