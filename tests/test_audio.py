from __future__ import annotations

import hashlib
import wave
from pathlib import Path

import numpy as np
import pytest

from tetris3d.audio import (
    SAMPLE_RATE,
    SOUND_FILENAMES,
    synthesize,
    write_sound_files,
)
from tetris3d.rules.game import GameEventKind


def test_every_game_event_has_its_own_wav_file() -> None:
    assert set(SOUND_FILENAMES) == set(GameEventKind)
    filenames = list(SOUND_FILENAMES.values())
    assert len(filenames) == len(set(filenames))
    assert all(filename.endswith(".wav") for filename in filenames)


@pytest.mark.parametrize("event", list(GameEventKind))
def test_synthesized_sounds_are_audible_clean_and_bounded(
    event: GameEventKind,
) -> None:
    samples = synthesize(event)

    assert samples.ndim == 1
    assert samples.dtype == np.float64
    assert SAMPLE_RATE // 20 <= len(samples) <= SAMPLE_RATE * 1.5
    assert np.all(np.isfinite(samples))
    assert 0.1 <= float(np.max(np.abs(samples))) <= 1.0
    assert float(np.sqrt(np.mean(samples**2))) > 0.01
    assert abs(float(samples[0])) <= 0.01
    assert abs(float(samples[-1])) <= 0.01


def test_sound_synthesis_is_deterministic_and_events_sound_different() -> None:
    digests: set[str] = set()
    for event in GameEventKind:
        first = synthesize(event)
        second = synthesize(event)
        assert np.array_equal(first, second)
        digests.add(hashlib.sha256(first.tobytes()).hexdigest())
    assert len(digests) == len(list(GameEventKind))


def test_write_sound_files_creates_only_valid_wav_assets(
    tmp_path: Path,
) -> None:
    directory = tmp_path / "nested" / "sounds"

    files = write_sound_files(directory)

    assert set(files) == set(GameEventKind)
    assert {path.name for path in directory.iterdir()} == set(
        SOUND_FILENAMES.values()
    )
    for event, path in files.items():
        assert path == directory / SOUND_FILENAMES[event]
        with wave.open(str(path), "rb") as wav_file:
            assert wav_file.getnchannels() == 1
            assert wav_file.getsampwidth() == 2
            assert wav_file.getframerate() == SAMPLE_RATE
            assert wav_file.getnframes() == len(synthesize(event))
            frames = wav_file.readframes(wav_file.getnframes())
        assert len(frames) == len(synthesize(event)) * 2
        pcm = np.frombuffer(frames, dtype="<i2")
        assert int(np.max(np.abs(pcm.astype(np.int32)))) > 500


def test_rewriting_sound_files_reproduces_the_same_bytes(
    tmp_path: Path,
) -> None:
    directory = tmp_path / "sounds"
    first = write_sound_files(directory)
    original = {
        event: path.read_bytes() for event, path in first.items()
    }

    second = write_sound_files(directory)

    for event, path in second.items():
        assert path.read_bytes() == original[event]
