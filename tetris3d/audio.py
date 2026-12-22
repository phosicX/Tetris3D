from __future__ import annotations

import wave
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Final, TypeAlias

import numpy as np
from numpy.typing import NDArray

from tetris3d.rules.game import GameEventKind

SAMPLE_RATE: Final[int] = 44100
SOUND_DIRECTORY_NAME: Final[str] = "sounds"

Samples: TypeAlias = NDArray[np.float64]


def _sample_count(duration_seconds: float) -> int:
    return max(1, int(round(duration_seconds * SAMPLE_RATE)))


def _tone(
    frequency: float,
    duration_seconds: float,
    *,
    end_frequency: float | None = None,
    harmonics: tuple[float, ...] = (1.0,),
    decay_seconds: float | None = None,
) -> Samples:
    """Build one enveloped tone, optionally sweeping its pitch."""
    count = _sample_count(duration_seconds)
    time = np.arange(count, dtype=np.float64) / SAMPLE_RATE
    if end_frequency is None:
        frequency_curve = np.full(count, frequency, dtype=np.float64)
    else:
        ratio = end_frequency / frequency
        frequency_curve = frequency * np.power(
            ratio, time / duration_seconds
        )
    phase = 2.0 * np.pi * np.cumsum(frequency_curve) / SAMPLE_RATE
    wave_data = np.zeros(count, dtype=np.float64)
    for harmonic, amplitude in enumerate(harmonics, start=1):
        wave_data += amplitude * np.sin(phase * harmonic)
    envelope = np.ones(count, dtype=np.float64)
    attack = max(1, int(0.004 * SAMPLE_RATE))
    envelope[:attack] *= np.linspace(0.0, 1.0, attack, dtype=np.float64)
    release = max(1, int(0.012 * SAMPLE_RATE))
    envelope[-release:] *= np.linspace(1.0, 0.0, release, dtype=np.float64)
    if decay_seconds is not None:
        envelope *= np.exp(-time / decay_seconds)
    return wave_data * envelope / sum(harmonics)


def _mix(
    duration_seconds: float,
    parts: tuple[tuple[float, Samples], ...],
) -> Samples:
    count = _sample_count(duration_seconds)
    mixed = np.zeros(count, dtype=np.float64)
    for start_seconds, samples in parts:
        start = int(round(start_seconds * SAMPLE_RATE))
        if start >= count:
            continue
        end = min(count, start + len(samples))
        mixed[start:end] += samples[: end - start]
    return mixed


def _finish(samples: Samples, *, peak: float = 0.9) -> Samples:
    highest = float(np.max(np.abs(samples))) if len(samples) else 0.0
    if highest > peak:
        samples = samples * (peak / highest)
    fade = min(len(samples), max(1, int(0.008 * SAMPLE_RATE)))
    samples[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float64)
    return np.ascontiguousarray(samples, dtype=np.float64)


def _rotate_sound() -> Samples:
    chirp = _tone(
        640.0, 0.075, end_frequency=980.0, decay_seconds=0.06
    )
    return _finish(chirp * 0.32)


def _lock_sound() -> Samples:
    body = _tone(
        190.0,
        0.14,
        end_frequency=96.0,
        harmonics=(1.0, 0.35),
        decay_seconds=0.07,
    )
    click = _tone(
        1200.0, 0.02, harmonics=(1.0, 0.5), decay_seconds=0.015
    )
    return _finish(_mix(0.14, ((0.0, body * 0.62), (0.0, click * 0.18))))


def _layer_clear_sound() -> Samples:
    parts = (
        (0.0, _tone(523.25, 0.22, decay_seconds=0.14) * 0.4),
        (0.07, _tone(659.25, 0.24, decay_seconds=0.16) * 0.4),
        (0.14, _tone(783.99, 0.3, decay_seconds=0.2) * 0.4),
        (
            0.0,
            _tone(1046.5, 0.16, harmonics=(1.0, 0.2), decay_seconds=0.07)
            * 0.12,
        ),
    )
    return _finish(_mix(0.45, parts))


def _combo_sound() -> Samples:
    notes = (659.25, 830.61, 987.77, 1318.51)
    parts: list[tuple[float, Samples]] = []
    for index, frequency in enumerate(notes):
        duration = 0.3 if index == len(notes) - 1 else 0.12
        volume = 0.44 if index == len(notes) - 1 else 0.34
        tone = _tone(
            frequency,
            duration,
            harmonics=(1.0, 0.3),
            decay_seconds=0.12,
        )
        parts.append((index * 0.055, tone * volume))
    return _finish(_mix(0.48, tuple(parts)))


def _top_out_sound() -> Samples:
    fall = _tone(
        330.0,
        0.55,
        end_frequency=82.0,
        harmonics=(1.0, 0.4),
        decay_seconds=0.35,
    )
    return _finish(_mix(0.55, ((0.0, fall * 0.55),)))


def _time_up_sound() -> Samples:
    parts = (
        (0.0, _tone(880.0, 0.18, decay_seconds=0.18) * 0.32),
        (0.11, _tone(659.25, 0.22, decay_seconds=0.2) * 0.32),
        (
            0.22,
            _tone(523.25, 0.35, harmonics=(1.0, 0.25), decay_seconds=0.24)
            * 0.36,
        ),
    )
    return _finish(_mix(0.6, parts))


@dataclass(frozen=True)
class SoundSpec:
    filename: str
    build: Callable[[], Samples]


SOUND_SPECS: Final[Mapping[GameEventKind, SoundSpec]] = MappingProxyType(
    {
        GameEventKind.ROTATE: SoundSpec("rotate.wav", _rotate_sound),
        GameEventKind.LOCK: SoundSpec("lock.wav", _lock_sound),
        GameEventKind.LAYER_CLEAR: SoundSpec(
            "clear.wav", _layer_clear_sound
        ),
        GameEventKind.COMBO: SoundSpec("combo.wav", _combo_sound),
        GameEventKind.TOP_OUT: SoundSpec("top_out.wav", _top_out_sound),
        GameEventKind.TIME_UP: SoundSpec("time_up.wav", _time_up_sound),
    }
)
SOUND_FILENAMES: Final[Mapping[GameEventKind, str]] = MappingProxyType(
    {event: spec.filename for event, spec in SOUND_SPECS.items()}
)


def synthesize(event: GameEventKind) -> Samples:
    """Return mono float samples in [-1, 1] for one gameplay event."""
    spec = SOUND_SPECS.get(event)
    if spec is None:
        raise ValueError(f"no sound is defined for {event!r}")
    return spec.build()


def _pcm16(samples: Samples) -> bytes:
    clipped = np.clip(samples, -1.0, 1.0)
    integers = np.round(clipped * 32767.0).astype("<i2")
    return integers.tobytes()


def write_wav(path: str | Path, samples: Samples) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(destination), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(SAMPLE_RATE)
        wav_file.writeframes(_pcm16(samples))


def write_sound_files(directory: str | Path) -> dict[GameEventKind, Path]:
    """Synthesize every gameplay sound as a WAV under ``directory``."""
    target = Path(directory)
    target.mkdir(parents=True, exist_ok=True)
    written: dict[GameEventKind, Path] = {}
    for event, spec in SOUND_SPECS.items():
        path = target / spec.filename
        write_wav(path, spec.build())
        written[event] = path
    return written
