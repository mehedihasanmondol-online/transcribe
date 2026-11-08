"""
Audio Gender (Male / Female) Voice Detector
Uses high-precision fundamental frequency (F0 / Pitch) tracking and acoustic features
via PyAV and FFT-accelerated YIN autocorrelation.
Supports full audio files and per-segment voiceover dialogue classification.
"""

import os
import av
import numpy as np


def load_audio_resampled(file_path: str, target_sr: int = 16000):
    """
    Decodes audio/video file to mono float32 NumPy array at target_sr (default 16kHz)
    using PyAV for fast, universal format support (wav, mp3, m4a, mp4, etc.)
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")

    with av.open(file_path) as container:
        in_stream = container.streams.audio[0]
        resampler = av.AudioResampler(format="flt", layout="mono", rate=target_sr)
        chunks = []

        for frame in container.decode(in_stream):
            resampled = resampler.resample(frame)
            if resampled:
                for r_frame in resampled:
                    chunks.append(r_frame.to_ndarray().flatten())

        if chunks:
            audio = np.concatenate(chunks)
        else:
            audio = np.array([], dtype=np.float32)

    # Normalize amplitude to [-1.0, 1.0]
    peak = np.max(np.abs(audio)) if len(audio) > 0 else 0.0
    if peak > 1e-6:
        audio = audio / peak

    return audio, target_sr


def extract_pitch_f0_yin(
    audio: np.ndarray,
    sr: int = 16000,
    f_min: float = 65.0,
    f_max: float = 330.0,
    frame_len: int = 1024,
    hop_len: int = 160,
    threshold: float = 0.20
):
    """
    FFT-accelerated YIN pitch tracking algorithm.
    Extracts fundamental frequency (F0) candidates and spectral centroids for voiced frames.
    """
    if len(audio) < 128:
        return np.array([]), np.array([])

    if len(audio) < frame_len:
        audio = np.pad(audio, (0, frame_len - len(audio)), mode="constant")

    tau_min = int(sr / f_max)
    tau_max = int(sr / f_min)

    pitches = []
    centroids = []

    for start in range(0, len(audio) - frame_len + 1, hop_len):
        frame = audio[start : start + frame_len]
        energy = np.mean(frame ** 2)
        if energy < 0.0003:
            # Silence or near-silence
            continue

        # FFT Autocorrelation
        n = frame_len
        padded = np.pad(frame, (0, n), mode="constant")
        fx = np.fft.rfft(padded)
        r = np.fft.irfft(fx * np.conj(fx))[:n]

        cum_sq = np.sum(frame ** 2)
        d = 2.0 * cum_sq - 2.0 * r
        d[0] = 0.0

        # Cumulative mean normalized difference function (CMNDF)
        cmndf = np.zeros(tau_max + 1, dtype=np.float32)
        cmndf[0] = 1.0
        running_sum = 0.0

        for tau in range(1, tau_max + 1):
            running_sum += d[tau]
            cmndf[tau] = (d[tau] * tau / running_sum) if running_sum > 0 else 1.0

        best_tau = None
        for tau in range(tau_min, tau_max):
            if cmndf[tau] < threshold:
                while tau + 1 < tau_max and cmndf[tau + 1] < cmndf[tau]:
                    tau += 1
                best_tau = tau
                break

        # Fallback to local minimum with relaxed threshold for deep/casual speech
        if best_tau is None:
            min_tau = np.argmin(cmndf[tau_min:tau_max]) + tau_min
            if cmndf[min_tau] < 0.65:
                best_tau = min_tau

        if best_tau and best_tau > 0:
            # Parabolic interpolation for sub-sample accuracy
            if 0 < best_tau < len(cmndf) - 1:
                alpha = cmndf[best_tau - 1]
                beta = cmndf[best_tau]
                gamma = cmndf[best_tau + 1]
                denom = alpha - 2.0 * beta + gamma
                if abs(denom) > 1e-10:
                    delta = 0.5 * (alpha - gamma) / denom
                    refined_tau = best_tau + delta
                else:
                    refined_tau = float(best_tau)
            else:
                refined_tau = float(best_tau)

            pitch = sr / refined_tau
            if f_min <= pitch <= f_max:
                pitches.append(pitch)

                # Compute spectral centroid for this voiced frame
                spec = np.abs(fx[: n // 2 + 1])
                freqs = np.fft.rfftfreq(n, 1.0 / sr)
                sc = np.sum(freqs * spec) / (np.sum(spec) + 1e-10)
                centroids.append(sc)

    return np.array(pitches), np.array(centroids)


def classify_gender_from_pitches(
    pitches: np.ndarray,
    centroids: np.ndarray = None,
    boundary_hz: float = 160.0
):
    """
    Classifies gender from an array of detected pitch frequencies and spectral centroids.
    Typical Adult Male F0: 85 - 155 Hz (median ~120 Hz)
    Typical Adult Female F0: 165 - 265 Hz (median ~210 Hz)
    Ambiguous region: 145 - 170 Hz (disambiguated with spectral centroid)
    """
    if len(pitches) < 2:
        return {
            "gender": "Unknown",
            "pitch_hz": 0.0,
            "confidence": 0.0,
            "voiced_frames": len(pitches)
        }

    med_pitch = float(np.median(pitches))

    effective_boundary = boundary_hz
    avg_sc = float(np.mean(centroids)) if centroids is not None and len(centroids) > 0 else 0.0

    # Disambiguation for borderline pitches (145 - 170 Hz)
    if 145.0 <= med_pitch <= 170.0 and avg_sc > 0.0:
        if avg_sc > 2000.0:
            effective_boundary = 145.0
        elif avg_sc < 1450.0:
            effective_boundary = 170.0

    male_frames = np.sum(pitches < effective_boundary)
    female_frames = np.sum(pitches >= effective_boundary)
    total_frames = len(pitches)

    if med_pitch < effective_boundary:
        gender = "Male"
        dist = effective_boundary - med_pitch
        dist_conf = min(0.99, max(0.55, 0.60 + (dist / 65.0) * 0.38))
        ratio_conf = male_frames / total_frames
        conf = 0.6 * dist_conf + 0.4 * ratio_conf
    else:
        gender = "Female"
        dist = med_pitch - effective_boundary
        dist_conf = min(0.99, max(0.55, 0.60 + (dist / 65.0) * 0.38))
        ratio_conf = female_frames / total_frames
        conf = 0.6 * dist_conf + 0.4 * ratio_conf

    return {
        "gender": gender,
        "pitch_hz": round(med_pitch, 1),
        "confidence": round(float(conf), 2),
        "voiced_frames": int(total_frames)
    }


def analyze_audio_gender(audio_path: str):
    """
    Analyzes an entire audio file and returns overall gender classification.
    """
    audio, sr = load_audio_resampled(audio_path)
    pitches, centroids = extract_pitch_f0_yin(audio, sr=sr)
    return classify_gender_from_pitches(pitches, centroids=centroids)


def detect_gender_for_segments(audio_path: str, segments: list, progress_cb=None):
    """
    Analyzes each segment in `segments` and enriches them with 'gender', 'gender_confidence', and 'pitch_hz'.
    Crucially uses exact word-level speech boundaries (seg['words']) to prevent bleed-through
    from adjacent speakers or pause silence.
    """
    audio, sr = load_audio_resampled(audio_path)
    total_audio_len = len(audio)

    all_file_pitches = []
    all_file_centroids = []
    enriched_segments = []
    male_count = 0
    female_count = 0

    total_segs = len(segments)
    for idx, seg in enumerate(segments):
        # Prioritize exact speech timestamps from word alignments
        words = seg.get("words", [])
        if words and words[0].get("start") is not None and words[-1].get("end") is not None:
            speech_start = max(0.0, words[0]["start"] - 0.02)
            speech_end = words[-1]["end"] + 0.02
        else:
            speech_start = float(seg.get("start_sec", 0.0))
            speech_end = float(seg.get("end_sec", 0.0))

        start_idx = max(0, int(round(speech_start * sr)))
        end_idx = min(total_audio_len, int(round(speech_end * sr)))

        if end_idx > start_idx + 128:
            seg_slice = audio[start_idx:end_idx]
            seg_pitches, seg_centroids = extract_pitch_f0_yin(seg_slice, sr=sr)
            if len(seg_pitches) > 0:
                all_file_pitches.extend(seg_pitches.tolist())
                all_file_centroids.extend(seg_centroids.tolist())
            classification = classify_gender_from_pitches(seg_pitches, centroids=seg_centroids)
        else:
            classification = {"gender": "Unknown", "pitch_hz": 0.0, "confidence": 0.0, "voiced_frames": 0}

        enriched_seg = dict(seg)
        enriched_seg["gender"] = classification["gender"]
        enriched_seg["gender_confidence"] = classification["confidence"]
        enriched_seg["pitch_hz"] = classification["pitch_hz"]
        enriched_segments.append(enriched_seg)

        if classification["gender"] == "Male":
            male_count += 1
        elif classification["gender"] == "Female":
            female_count += 1

        if progress_cb:
            progress_cb(idx + 1, total_segs)

    # Compute overall audio file gender
    if all_file_pitches:
        overall = classify_gender_from_pitches(
            np.array(all_file_pitches),
            centroids=np.array(all_file_centroids)
        )
    else:
        overall = {"gender": "Unknown", "pitch_hz": 0.0, "confidence": 0.0, "voiced_frames": 0}

    overall["male_segments"] = male_count
    overall["female_segments"] = female_count
    overall["total_segments"] = total_segs

    return enriched_segments, overall


if __name__ == "__main__":
    import sys
    test_files = ["liverpool_sample.wav", "test_voiceover.wav", "male-female-sample.MP3"]
    for tf in test_files:
        if os.path.exists(tf):
            print(f"\nAnalyzing: {tf}")
            res = analyze_audio_gender(tf)
            print(f"Result: {res['gender']} | Confidence: {res['confidence']*100:.1f}% | Median Pitch: {res['pitch_hz']} Hz | Voiced Frames: {res['voiced_frames']}")
