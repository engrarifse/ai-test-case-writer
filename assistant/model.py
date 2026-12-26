"""Talks to the language model. All answers are saved, so a stopped run continues, and a run can be repeated without the model."""
import hashlib
import json
import os
import re
import socket
import time
import urllib.error
import urllib.request
from pathlib import Path

TRIES, PAUSE = 4, 15     # seconds between two tries
ANSWERS = Path(__file__).parent.parent / "answers"


class ModelError(Exception):
    pass


class ModelStopped(ModelError):
    """The model crashed or cannot be reached. Ollama starts it again by itself, so another try makes sense."""


def ask_ollama(model, messages, schema, url):
    """The model on your own computer. Nothing leaves it."""
    data = {"model": model, "messages": messages, "stream": False, "format": schema, "options": {"temperature": 0, "seed": 1, "num_ctx": 4096, "num_predict": 1500}}
    return post(f"{url}/api/chat", data, {})["message"]["content"]


def ask_other(model, messages, schema, url):
    """Any service with the OpenAI format. The key comes from the environment and is never saved."""
    key = os.environ.get("MODEL_KEY", "")
    if not url.startswith("https://") and not re.match(r"http://(127\.0\.0\.1|localhost)[:/]", url):
        raise ModelError("The address must start with https")
    data = {"model": model, "messages": messages, "temperature": 0, "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "schema": schema}}}
    return post(f"{url}/chat/completions", data, {"Authorization": f"Bearer {key}"} if key else {})["choices"][0]["message"]["content"]


def post(url, data, headers):
    request = urllib.request.Request(url, json.dumps(data).encode(), {"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(request, timeout=1800) as answer:
            return json.loads(answer.read())
    except urllib.error.HTTPError as error:
        raise (ModelStopped if error.code >= 500 else ModelError)(f"The model says {error.code}: {error.read()[:200].decode('utf-8', 'replace')}") from error
    except (urllib.error.URLError, socket.timeout, ConnectionError, ValueError) as error:
        raise ModelStopped(f"No answer from {url}. Is Ollama running? ({error})") from error


class Model:
    """Saved answers first, then the real model. With the name demo there are only saved answers, written by hand."""

    def __init__(self, name, url=None, folder=ANSWERS, ask=None):
        self.name, self.seconds, self.asked = name, 0.0, 0
        self.ask = ask or (ask_other if url else ask_ollama)
        self.url = (url or os.environ.get("OLLAMA_HOST_URL", "http://127.0.0.1:11434")).rstrip("/")
        self.file = folder / (re.sub(r"[^\w.-]", "_", name) + ".json")
        self.saved = json.loads(self.file.read_text(encoding="utf-8")) if self.file.exists() else {}

    def patient(self, messages, schema):
        for left in reversed(range(TRIES)):
            try:
                return self.ask(self.name, messages, schema, self.url)
            except ModelStopped as error:
                if not left:
                    raise
                print(f"{error}\nTrying again in {PAUSE} seconds", flush=True)
                time.sleep(PAUSE)

    def __call__(self, label, messages, schema):
        """(the answer as data, or None if it is not JSON). label is only for reading, for example WIN-1/write/0"""
        key = f"{label}/{hashlib.sha256(json.dumps([messages, schema], sort_keys=True).encode()).hexdigest()[:12]}"
        if self.name == "demo":
            text = self.saved.get(label, "{}")
        elif key in self.saved:
            text = self.saved[key]["answer"]
            self.seconds += self.saved[key]["seconds"]
        else:
            start = time.monotonic()
            try:
                text = self.patient(messages, schema)
            except (KeyError, IndexError, TypeError) as error:
                raise ModelError(f"The answer has an unknown form: {error!r}") from error
            used = round(time.monotonic() - start, 1)
            self.seconds += used
            self.saved[key] = {"answer": text, "seconds": used}
            self.file.parent.mkdir(exist_ok=True)
            self.file.write_text(json.dumps(self.saved, indent=1), encoding="utf-8")
        self.asked += 1
        try:
            return json.loads(text) if isinstance(text, str) else text
        except ValueError:
            return None
