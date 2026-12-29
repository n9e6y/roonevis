"""Every number we expect to adjust once we have her laptop and her recordings.

To try a value without touching code, put it in `tuning.json` in the data folder:
    {"threads": 4, "core_max": 16}
"""

import json
import os
from dataclasses import dataclass, fields, replace
from pathlib import Path


@dataclass(frozen=True)
class Tuning:
    # Local recognition
    local_model: str = "shenava-transducer"  # the choices are in engines/shenava.py. `roonevis get-model --list`
    threads: int = 0  # 0 = half of the logical processors, at most 4

    # Cutting, in seconds. core_max + 2 * context must stay within what the model can hear at once.
    core_min: float = 8.0
    core_max: float = 18.0
    context: float = 1.0
    model_window: float = 20.0

    # Online, only for a service that refuses long recordings, in seconds. OpenRouter gives up after 60 seconds of work.
    # Not measured yet: how long it needs for a part of this length.
    online_min: float = 240.0
    online_max: float = 420.0
    online_context: float = 2.0

    # Joining, in seconds
    pair_tolerance: float = 0.7
    near: float = 0.35

    # Text
    paragraph_pause: float = 2.0
    paragraph_soft_after: float = 60.0  # after this long, a shorter pause is enough
    paragraph_soft_pause: float = 0.6

    # Marks
    unwritten_speech: float = 1.5
    unsure_below: float = 0.4

    def worker_threads(self) -> int:
        return self.threads or max(1, min(4, (os.cpu_count() or 2) // 2))

    def __post_init__(self) -> None:
        if self.core_max + 2 * self.context > self.model_window + 1e-9:
            raise ValueError("core_max + 2 * context is longer than the model can hear at once")
        if not 0 < self.core_min < self.core_max:
            raise ValueError("core_min must lie between 0 and core_max")

    def for_parts(self) -> "Tuning":
        """The same rules for cutting and joining, with the long parts that we send online."""
        return replace(self, core_min=self.online_min, core_max=self.online_max, context=self.online_context,
                       model_window=self.online_max + 2 * self.online_context)


def load(folder: Path) -> Tuning:
    path = folder / "tuning.json"
    if not path.exists():
        return Tuning()
    given = json.loads(path.read_text(encoding="utf-8"))
    known = {f.name for f in fields(Tuning)}
    unknown = set(given) - known
    if unknown:
        raise ValueError(f"tuning.json has unknown names: {', '.join(sorted(unknown))}")
    return replace(Tuning(), **given)
