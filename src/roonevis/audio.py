"""Reading recordings. Originals are only ever opened for reading.

A two-hour recording held in memory as floats takes about 460 MB. So we decode to a temporary
16-bit file and read only the seconds we need.
"""

import json
import os
import wave
from collections.abc import Callable
from pathlib import Path

import av
import numpy as np

RATE = 16_000
FRAME = 0.02  # seconds per loudness value
POINTS = 48  # along the drawing beside a text. With more, the lines turn into spikes


class AudioError(Exception):
    """`kind` is "missing", "no_sound" or "broken"."""

    def __init__(self, kind: str):
        super().__init__(kind)
        self.kind = kind


class Stopped(Exception):
    """She paused, or the app is closing."""


def _open(path: Path):
    if not path.exists():
        raise AudioError("missing")
    try:
        container = av.open(str(path))
    except (av.FFmpegError, OSError) as error:
        raise AudioError("broken") from error
    if not container.streams.audio:
        container.close()
        raise AudioError("no_sound")
    return container


def probe(path: Path) -> float:
    """Length in seconds, as the file claims it. Decoding gives the true length."""
    with _open(path) as container:
        stream = container.streams.audio[0]
        if stream.duration:
            return float(stream.duration * stream.time_base)
        if container.duration:
            return container.duration / av.time_base
        # No length in the header, as with some phone recorders: count it.
        seconds = 0.0
        for frame in container.decode(stream):
            seconds += frame.samples / frame.sample_rate
        if not seconds:
            raise AudioError("no_sound")
        return seconds


class _Mono:
    """Resample to one channel. Some recordings change their format midway, so start afresh when that happens."""

    def __init__(self, **target):
        self.target, self.shape, self.inner = target, None, None

    def push(self, frame):
        shape = (frame.format.name, frame.layout.name, frame.sample_rate)
        if shape != self.shape:
            yield from self.end()
            self.shape, self.inner = shape, av.AudioResampler(layout="mono", **self.target)
        frame.pts = None
        yield from self.inner.resample(frame)

    def end(self):
        if self.inner:
            yield from self.inner.resample(None)
            self.inner = None


def _samples(container, damaged: list[float]):
    """Yield mono 16 kHz blocks. A damaged packet is noted, not fatal."""
    stream = container.streams.audio[0]
    mono = _Mono(format="s16", rate=RATE)
    at = 0.0
    for packet in container.demux(stream):
        try:
            frames = packet.decode()
        except av.FFmpegError:
            damaged.append(at)
            continue
        for frame in frames:
            at += frame.samples / frame.sample_rate
            for out in mono.push(frame):
                yield out.to_ndarray().reshape(-1)
    for out in mono.end():
        yield out.to_ndarray().reshape(-1)


def decode(path: Path, target: Path, stop: Callable[[], bool] = lambda: False) -> None:
    """Write `target` as raw 16-bit samples, and the times of damaged spots beside it."""
    damaged: list[float] = []
    part = target.with_suffix(".part")
    with _open(path) as container, open(part, "wb") as out:
        for block in _samples(container, damaged):
            if stop():
                raise Stopped
            out.write(block.astype("<i2").tobytes())
    if part.stat().st_size == 0:
        part.unlink()
        raise AudioError("broken" if damaged else "no_sound")
    target.with_suffix(".damaged").write_text(json.dumps(damaged))  # first, so it exists whenever `target` does
    os.replace(part, target)


def clip(pcm: Path, start: float, end: float, target: Path, stop: Callable[[], bool] = lambda: False) -> None:
    """A small copy of one stretch, for uploading."""
    sound = target.with_suffix(".wav")
    first = max(0, round(start * RATE))
    raw = np.fromfile(pcm, dtype="<i2", count=max(0, round(end * RATE) - first), offset=first * 2)
    with wave.open(str(sound), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(raw.tobytes())
    shrink(sound, target, stop)
    sound.unlink()


def damaged_spots(pcm: Path) -> list[float]:
    return json.loads(pcm.with_suffix(".damaged").read_text())


def length(pcm: Path) -> float:
    return pcm.stat().st_size / 2 / RATE


def read(pcm: Path, start: float, end: float) -> np.ndarray:
    first = max(0, round(start * RATE))
    count = max(0, round(end * RATE) - first)
    raw = np.fromfile(pcm, dtype="<i2", count=count, offset=first * 2)
    return raw.astype(np.float32) / 32768


STEP = round(RATE * FRAME)
MINUTE = STEP * 3000


def _decibels(samples: np.ndarray) -> np.ndarray:
    block = samples.astype(np.float32) / 32768
    padded = np.pad(block, (0, -len(block) % STEP)).reshape(-1, STEP)
    return 10 * np.log10(np.mean(padded**2, axis=1) + 1e-10)


def loudness(pcm: Path) -> np.ndarray:
    """Loudness in decibels for each 20 ms, read a minute at a time."""
    data = np.memmap(pcm, dtype="<i2", mode="r")
    return np.concatenate([_decibels(data[at : at + MINUTE]) for at in range(0, len(data), MINUTE)])


def loudness_of(path: Path) -> np.ndarray:
    """The same, straight from a recording that is not decoded any more. Only a minute of it is in memory."""
    result, waiting, size = [], [], 0
    try:
        with _open(path) as container:
            for block in _samples(container, []):
                waiting.append(block)
                size += len(block)
                if size >= MINUTE:
                    joined = np.concatenate(waiting)
                    whole = size - size % STEP
                    result.append(_decibels(joined[:whole]))
                    waiting, size = [joined[whole:]], size - whole
    except av.FFmpegError as error:
        raise AudioError("broken") from error
    if size:
        result.append(_decibels(np.concatenate(waiting)))
    if not result:
        raise AudioError("no_sound")
    return np.concatenate(result)


def shape(levels: np.ndarray) -> list[float]:
    """How loud each part of the recording is, from 0 to 1, for the drawing beside its text. Decides nothing else.

    Against the loud parts of the same recording, so a quiet one has a shape too, and one bang doesn't flatten the rest.
    The power below 1 keeps a far voice visible beside a near one.
    """
    if not len(levels):
        return [0.0] * POINTS
    total = np.concatenate([[0.0], np.cumsum(10.0 ** (levels.astype(np.float64) / 10))])
    edges = np.linspace(0, len(levels), POINTS + 1)
    loud = np.sqrt(np.maximum(0, np.diff(np.interp(edges, np.arange(len(total)), total))) / (len(levels) / POINTS))
    full = max(float(np.percentile(loud, 95)), 0.003)  # nearly silence stays thin
    return [round(float(v), 3) for v in np.minimum(1, loud / full) ** 0.75]


def shrink(path: Path, target: Path, stop: Callable[[], bool] = lambda: False, kbps: int = 48) -> None:
    """A small mono Opus copy, about 22 MB an hour, for uploading or for playing in the panel."""
    part = target.with_suffix(".part")
    with _open(path) as container, av.open(str(part), "w", format="ogg") as out:
        stream = out.add_stream("libopus", rate=48_000, layout="mono")
        stream.codec_context.bit_rate = kbps * 1000
        mono = _Mono(format=stream.codec_context.format, rate=48_000)
        spare = av.AudioFifo()  # the encoder wants exactly 20 ms at a time
        source = container.streams.audio[0]

        def write(frames, last=False):
            for frame in frames:
                frame.pts = None
                spare.write(frame)
            for frame in spare.read_many(960):
                out.mux(stream.encode(frame))
            if last and spare.samples:
                out.mux(stream.encode(spare.read()))

        for packet in container.demux(source):
            if stop():
                raise Stopped
            try:
                frames = packet.decode()
            except av.FFmpegError:
                continue
            for frame in frames:
                write(mono.push(frame))
        write(mono.end(), last=True)
        out.mux(stream.encode(None))
    os.replace(part, target)
