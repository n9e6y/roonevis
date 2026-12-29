"""ElevenLabs Scribe v3. Price and parameters checked on 27 December 2026.

We use the standard library for the upload because we must know exactly when the last byte has left.
Before that, a broken connection cost nothing. After it, the service may have charged for the work.
"""

import http.client
import json
import math
import os
import ssl
import uuid
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from urllib.parse import urlsplit

from .. import system
from ..audio import Stopped
from ..model import Word
from . import EngineError

ADDRESS = "https://api.elevenlabs.io/v1/speech-to-text"
FIELDS = {
    "model_id": "scribe_v3",
    "language_code": "fas",
    "timestamps_granularity": "word",
    "tag_audio_events": "false",  # no "(laughter)" in her text
    "diarize": "false",
    "no_verbatim": "false",  # keep filler words and false starts
}


def _error(status: int, body: str) -> EngineError:
    said = body.lower()
    if "quota" in said or "credit" in said or status == 402:
        return EngineError("no_credit", detail=body[:300])
    if status in (401, 403):
        return EngineError("bad_key", detail=body[:300])
    if status == 429:
        return EngineError("busy")
    if status >= 500:
        # It broke while working. We can't know what was charged.
        return EngineError("lost_reply", charged=True, detail=str(status))
    return EngineError("rejected", detail=f"{status} {body[:300]}")


def _letters(text: str) -> str:
    return "".join(filter(str.isalnum, text))


class Scribe:
    id = "elevenlabs-scribe-v3"
    dollars_per_hour = 0.20
    takes_long = True  # up to 15 hours
    service, fields, answer_wait = "elevenlabs", FIELDS, 30 * 60
    refusal = staticmethod(_error)

    def __init__(self, address: str | None = None):
        self.address = urlsplit(address or os.environ.get("ROONEVIS_SCRIBE_ADDRESS") or ADDRESS)

    def signed(self, key: str) -> tuple[str, str]:
        return "xi-api-key", key

    def _connect(self, timeout: float = 60) -> http.client.HTTPConnection:
        if self.address.scheme == "http":  # only for the test server on this computer
            if self.address.hostname not in ("127.0.0.1", "localhost"):
                raise ValueError("recordings are never sent without encryption")
            return http.client.HTTPConnection(self.address.netloc, timeout=timeout)
        return http.client.HTTPSConnection(self.address.netloc, timeout=timeout, context=ssl.create_default_context())

    def send(self, audio: Path, on_sent: Callable[[], None], stop: Callable[[], bool]) -> str:
        key = system.read_key(self.service)
        if not key:
            raise EngineError("no_key")
        edge = uuid.uuid4().hex
        head = "".join(f'--{edge}\r\nContent-Disposition: form-data; name="{n}"\r\n\r\n{v}\r\n'
                       for n, v in self.fields.items())
        # The recording's real name can hold a teacher's name. The service doesn't need it.
        head += (f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="recording.ogg"\r\n'
                 "Content-Type: audio/ogg\r\n\r\n")
        opening, closing = head.encode(), f"\r\n--{edge}--\r\n".encode()

        connection = self._connect()
        sent = False
        try:
            connection.putrequest("POST", self.address.path)
            connection.putheader(*self.signed(key))
            connection.putheader("Content-Type", f"multipart/form-data; boundary={edge}")
            connection.putheader("Content-Length", str(len(opening) + audio.stat().st_size + len(closing)))
            connection.endheaders()
            connection.send(opening)
            with open(audio, "rb") as file:
                while block := file.read(2**16):
                    if stop():
                        raise Stopped
                    connection.send(block)
            # Mark it before the last bytes leave. A crash in between must count as "maybe charged".
            on_sent()
            sent = True
            connection.send(closing)
            connection.sock.settimeout(self.answer_wait)
            reply = connection.getresponse()
            body = reply.read().decode("utf-8", errors="replace")
        except (OSError, http.client.HTTPException) as error:
            if sent:
                raise EngineError("lost_reply", charged=True, detail=type(error).__name__) from error
            early = self._early_answer(connection)
            raise early or EngineError("offline", detail=type(error).__name__) from error
        finally:
            connection.close()
        if reply.status != 200:
            raise self.refusal(reply.status, body)
        return body

    def _early_answer(self, connection) -> EngineError | None:
        """A service that refuses a key may answer and hang up during the upload. Read what it said."""
        if connection.sock is None:
            return None
        try:
            connection.sock.settimeout(5)
            reply = connection.getresponse()
            error = self.refusal(reply.status, reply.read().decode("utf-8", errors="replace"))
        except (OSError, http.client.HTTPException):
            return None
        error.charged = False  # it never got the whole recording
        return error if error.kind != "lost_reply" else None

    def credit(self) -> dict | None:
        return None

    def read(self, reply: str) -> list[Word]:
        """Also reads OpenRouter's form of it: a recording may have answers from both."""
        answer = json.loads(reply)
        items = [(i, (i.get("text") or i.get("word") or "").strip()) for i in answer.get("words") or []]
        whole = (answer.get("text") or "").split()
        incomplete = len(_letters("".join(whole))) > sum(len(_letters(text)) for _, text in items)  # a missing comma is no word
        if incomplete or any(i.get("start") is None or i.get("end") is None for i, text in items if text):
            # The text is paid for, so every word of it counts, also without its time.
            return [Word(text, 0.0, 0.0, timed=False) for text in whole or [t for _, t in items if t]]
        words = []
        for item, text in items:
            if item.get("type", "word") != "word" or not text:
                continue
            chance = item.get("logprob")
            confidence = item.get("confidence") if chance is None else round(math.exp(min(0.0, chance)), 3)
            words.append(Word(text, float(item["start"]), float(item["end"]), confidence))
        if [_letters(w.text) for w in words] == [_letters(t) for t in whole]:  # a service may leave out the punctuation here
            return [replace(w, text=t) for w, t in zip(words, whole)]
        return words
