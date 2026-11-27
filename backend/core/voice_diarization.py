"""Lightweight local multi-speaker detection for mono microphone input.

Air-gapped and CPU-only: no external models. Speech segments are split by silence,
then grouped by acoustic signature (pitch proxy and loudness) into speaker clusters.
The result is a bounded observation, not a claim of biometric identification.
"""
import math
from dataclasses import dataclass, field
from typing import List, Tuple

import numpy as np

SAMPLE_RATE = 16000
FRAME = 320          # 20 ms
MIN_GAP_FRAMES = 18  # ~360 ms of silence splits utterances
MIN_SPEECH_FRAMES = 8


@dataclass
class SpeakerSegment:
    speaker: int
    start: float
    end: float
    duration: float
    pitch_hz: float
    loudness: float
    pcm: bytes


def _frame_energy(audio: np.ndarray) -> np.ndarray:
    n = audio.shape[0] // FRAME
    if n == 0:
        return np.zeros(0, dtype=np.float32)
    return np.sqrt(np.mean(audio[:n * FRAME].reshape(n, FRAME) ** 2, axis=1))


def _pitch_hz(segment_audio: np.ndarray) -> float:
    """Autocorrelation peak as a coarse F0 proxy (no external model)."""
    centered = segment_audio - float(np.mean(segment_audio))
    if centered.size < 64:
        return 0.0
    size = min(centered.size, SAMPLE_RATE // 2)
    corr = np.correlate(centered[:size], centered[:size], mode='full')[size - 1:]
    lag = int(np.argmax(corr[20:])) + 20
    if lag <= 0:
        return 0.0
    return SAMPLE_RATE / lag


def split_speech_segments(pcm_bytes: bytes) -> List[SpeakerSegment]:
    audio = np.frombuffer(pcm_bytes, dtype='<i2').astype(np.float32) / 32768.0
    if audio.size == 0:
        return []
    energy = _frame_energy(audio)
    if energy.size == 0:
        return []
    threshold = max(0.004, float(np.median(energy)) * 0.5)
    speech = energy >= threshold

    # Segment ranges.
    ranges: List[Tuple[int, int]] = []
    start = None
    silence_run = 0
    for i, is_speech in enumerate(speech):
        if is_speech:
            silence_run = 0
            if start is None:
                start = i
        else:
            if start is not None:
                silence_run += 1
                if silence_run >= MIN_GAP_FRAMES:
                    ranges.append((start, i - silence_run))
                    start = None
    if start is not None:
        ranges.append((start, speech.size))

    segments: List[SpeakerSegment] = []
    for a, b in ranges:
        frames = b - a
        if frames < MIN_SPEECH_FRAMES:
            continue
        chunk = audio[a * FRAME: b * FRAME]
        # Trim leading/trailing low-energy frames.
        e = energy[a:b]
        idx = np.where(e >= threshold)[0]
        if idx.size == 0:
            continue
        first, last = int(idx[0]), int(idx[-1])
        chunk = chunk[first * FRAME: (last + 1) * FRAME]
        segments.append(SpeakerSegment(
            speaker=-1,
            start=(a + first) * FRAME / SAMPLE_RATE,
            end=(a + last + 1) * FRAME / SAMPLE_RATE,
            duration=len(chunk) / SAMPLE_RATE,
            pitch_hz=_pitch_hz(chunk),
            loudness=float(np.sqrt(np.mean(chunk ** 2))),
            pcm=chunk.tobytes(),
        ))
    return segments


def cluster_speakers(segments: List[SpeakerSegment]) -> Tuple[int, List[SpeakerSegment]]:
    """Assign speaker ids by pitch/loudness proximity; returns (speaker_count, segments)."""
    if not segments:
        return 0, segments

    clusters: List[dict] = []
    for seg in segments:
        assigned = None
        for c in clusters:
            if seg.pitch_hz and c['pitch']:
                pitch_ratio = abs(seg.pitch_hz - c['pitch']) / max(c['pitch'], 1.0)
            else:
                pitch_ratio = 0.0
            loud_ratio = abs(seg.loudness - c['loudness']) / max(c['loudness'], 1e-6)
            if pitch_ratio <= 0.14 and loud_ratio <= 0.30:
                assigned = c
                break
        if assigned is None:
            clusters.append({'pitch': seg.pitch_hz, 'loudness': seg.loudness,
                             'count': 1, 'label': len(clusters)})
            seg.speaker = len(clusters) - 1
        else:
            assigned['count'] += 1
            # Running average keeps the cluster stable.
            assigned['pitch'] = (assigned['pitch'] + seg.pitch_hz) / 2.0
            assigned['loudness'] = (assigned['loudness'] + seg.loudness) / 2.0
            seg.speaker = assigned['label']
    return len(clusters), segments


def analyze(pcm_bytes: bytes) -> Tuple[int, List[SpeakerSegment]]:
    segments = split_speech_segments(pcm_bytes)
    count, segments = cluster_speakers(segments)
    return count, segments
