"""The same ElevenLabs Scribe v3, paid through an OpenRouter account. Price and parameters checked on 29 December 2026.

What differs from going there directly: at most 25 MB, and OpenRouter gives up after 60 seconds of work, so the worker
sends a long recording in parts. It has an endpoint that keeps nothing after answering, and we accept no other.
"""

import http.client
import json
import os
from urllib.parse import urlsplit

from .. import system
from . import EngineError
from .scribe import Scribe

ADDRESS = "https://openrouter.ai/api/v1/audio/transcriptions"
FIELDS = {
    "model": "elevenlabs/scribe-v3",
    "language": "fa",
    "response_format": "verbose_json",
    "timestamp_granularities[]": "word",
    "provider": json.dumps({
        "only": ["elevenlabs"], "zdr": True, "data_collection": "deny",
        "options": {"elevenlabs": {"tag_audio_events": False, "no_verbatim": False}},  # as in scribe.py
    }),
}


def _error(status: int, body: str) -> EngineError:
    said, detail = body.lower(), f"{status} {body[:300]}"
    if status == 408 or status >= 500:
        # It may have been working on it. Their promise not to charge for failures doesn't mention transcription.
        return EngineError("lost_reply", charged=True, detail=detail)
    if status in (404, 429) or "in_flight" in said:  # 404: nobody who keeps nothing is free just now
        return EngineError("busy", detail=detail)
    if status == 402 or (status == 403 and ("limit" in said or "budget" in said)):  # 403: the key's own limit is spent
        return EngineError("no_credit", detail=detail)
    if status in (401, 403):
        return EngineError("bad_key", detail=detail)
    return EngineError("rejected", detail=detail)


class OpenRouter(Scribe):
    id = "openrouter-scribe-v3"
    takes_long = False
    service, fields, answer_wait = "openrouter", FIELDS, 5 * 60
    refusal = staticmethod(_error)

    def __init__(self, address: str | None = None):
        self.address = urlsplit(address or os.environ.get("ROONEVIS_OPENROUTER_ADDRESS") or ADDRESS)

    def signed(self, key: str) -> tuple[str, str]:
        return "Authorization", f"Bearer {key}"

    def send(self, audio, on_sent, stop) -> str:
        body = super().send(audio, on_sent, stop)
        try:
            answer = json.loads(body)
        except ValueError:
            answer = None
        if not isinstance(answer, dict) or answer.get("error") or not ("text" in answer or "words" in answer):
            # Even a refusal: under the status 200 the work may have begun. Kept, but not in the log: it can hold her text.
            raise EngineError("lost_reply", charged=True, detail=f"an answer without a text, {len(body)} characters", reply=body)
        return body

    def credit(self) -> dict:
        """What the key can still spend: its own limit or the account's credit, whichever ends first."""
        key = self._ask("/key")
        try:
            left, used = (None if key.get(name) is None else float(key[name]) for name in ("limit_remaining", "usage"))
        except (AttributeError, TypeError, ValueError) as error:
            raise EngineError("busy", detail="not understood") from error
        known = [] if left is None else [left]
        try:
            account = self._ask("/credits")
            known.append(float(account["total_credits"]) - float(account["total_usage"]))
        except (EngineError, KeyError, TypeError, ValueError):
            pass  # not every key may see the account
        return {"left": max(0.0, min(known)) if known else None, "used": used}

    def _ask(self, what: str) -> dict:
        key = system.read_key(self.service)
        if not key:
            raise EngineError("no_key")
        connection = self._connect(timeout=15)
        try:
            connection.request("GET", self.address.path.removesuffix("/audio/transcriptions") + what,
                               headers=dict([self.signed(key)]))
            reply = connection.getresponse()
            body = reply.read()
            if reply.status == 200:
                return json.loads(body)["data"]
        except (OSError, http.client.HTTPException) as error:
            raise EngineError("offline", detail=type(error).__name__) from error
        except (ValueError, KeyError, TypeError) as error:
            raise EngineError("busy", detail="not understood") from error
        finally:
            connection.close()
        raise EngineError("bad_key" if reply.status == 401 else "busy", detail=str(reply.status))
