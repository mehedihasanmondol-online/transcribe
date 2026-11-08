"""
Pause-based Voiceover Transcription Tool
Splits transcription based on natural voiceover pauses and punctuation breaks (. , ! ?)
Outputs custom format (00:00–00:04 | Text), standard SRT, and Interactive HTML5 Sync Previewer.
"""

import sys
import os
import argparse
from datetime import timedelta
from preview_generator import generate_interactive_preview
from gender_detector import detect_gender_for_segments


def format_timestamp_short(seconds: float) -> str:
    """Formats seconds to MM:SS (or HH:MM:SS if >= 1 hour)"""
    total_seconds = int(round(seconds))
    hours = total_seconds // 3600
    minutes = (total_seconds % 3600) // 60
    secs = total_seconds % 60
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def format_timestamp_srt(seconds: float) -> str:
    """Formats seconds to HH:MM:SS,mmm for standard SRT"""
    td = timedelta(seconds=seconds)
    total_seconds = td.total_seconds()
    hours = int(total_seconds // 3600)
    minutes = int((total_seconds % 3600) // 60)
    secs = int(total_seconds % 60)
    millis = int(round((total_seconds - int(total_seconds)) * 1000))
    if millis >= 1000:
        millis = 999
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def transcribe_by_pause(
    audio_path: str,
    model_size: str = "base.en",
    device: str = "auto",
    min_pause: float = 0.22,
    punct_pause: float = 0.08,
    language: str = "en",
    export_html: bool = False,
    detect_gender: bool = False
):
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        print("Error: 'faster-whisper' library is not installed.")
        print("Please run: pip install faster-whisper")
        sys.exit(1)

    if not os.path.exists(audio_path):
        print(f"Error: Audio file not found at '{audio_path}'")
        sys.exit(1)

    print(f"\n[1/4] Loading Whisper model '{model_size}'...")

    # Auto-detect device if requested
    compute_type = "int8"
    chosen_device = device
    if chosen_device == "auto":
        chosen_device = "cpu"
        compute_type = "int8"

    model = WhisperModel(model_size, device=chosen_device, compute_type=compute_type)

    print(f"[2/4] Transcribing '{os.path.basename(audio_path)}' with word-level timestamps...")
    vad_parameters = {
        "min_silence_duration_ms": int(min_pause * 1000),
        "speech_pad_ms": 100
    }

    segments, info = model.transcribe(
        audio_path,
        word_timestamps=True,
        vad_filter=True,
        vad_parameters=vad_parameters,
        language=language if language != "auto" else None
    )

    print(f"Detected language: {info.language} (probability: {info.language_probability:.2f})")
    print(f"[3/4] Processing natural pauses and punctuation breaks...")

    all_words = []
    for segment in segments:
        if segment.words:
            for word in segment.words:
                cleaned_word = word.word.strip()
                if cleaned_word and word.start is not None and word.end is not None:
                    all_words.append({
                        "word": cleaned_word,
                        "start": word.start,
                        "end": word.end,
                        "probability": word.probability
                    })

    if not all_words:
        print("No speech detected in audio file.")
        return

    # 1. Group words into raw pause segments
    raw_segments = []
    current_segment_words = []
    current_segment_word_objs = []
    current_start = all_words[0]["start"]
    punctuation_marks = (",", ".", "!", "?", ";", ":", "-", "—")

    for i, w in enumerate(all_words):
        current_segment_words.append(w["word"])
        current_segment_word_objs.append(w)
        is_last_word = (i == len(all_words) - 1)

        if is_last_word:
            raw_segments.append({
                "start": current_start,
                "end": w["end"],
                "text": " ".join(current_segment_words),
                "words": list(current_segment_word_objs)
            })
            break

        next_w = all_words[i + 1]
        gap = max(0.0, next_w["start"] - w["end"])
        ends_with_punct = any(w["word"].endswith(p) for p in punctuation_marks)

        should_split = False
        if ends_with_punct and gap >= punct_pause:
            should_split = True
        elif gap >= min_pause:
            should_split = True

        if should_split:
            raw_segments.append({
                "start": current_start,
                "end": w["end"],
                "text": " ".join(current_segment_words),
                "words": list(current_segment_word_objs)
            })
            current_segment_words = []
            current_segment_word_objs = []
            current_start = next_w["start"]

    # 2. Build continuous timeline segments
    continuous_segments = []
    current_sec = 0

    for idx, seg in enumerate(raw_segments):
        is_last = (idx == len(raw_segments) - 1)
        if is_last:
            target_sec = int(round(seg["end"]))
            end_sec = max(current_sec + 1, target_sec)
        else:
            next_seg = raw_segments[idx + 1]
            target_sec = int(round(next_seg["start"]))
            end_sec = max(current_sec + 1, target_sec)

        start_str = format_timestamp_short(current_sec)
        end_str = format_timestamp_short(end_sec)

        continuous_segments.append({
            "start_sec": current_sec,
            "end_sec": end_sec,
            "start_str": start_str,
            "end_str": end_str,
            "text": seg["text"],
            "words": seg.get("words", [])
        })
        current_sec = end_sec

    print(f"[4/4] Generated {len(continuous_segments)} continuous pause-based segments.")

    overall_gender = None
    if detect_gender:
        print("[*] Detecting speaker voice gender (Male / Female)...")
        try:
            continuous_segments, overall_gender = detect_gender_for_segments(audio_path, continuous_segments)
            if overall_gender and overall_gender.get("gender") in ["Male", "Female"]:
                print(f"Detected Speaker: {overall_gender['gender']} ({int(overall_gender['confidence']*100)}% confidence, {overall_gender['pitch_hz']} Hz)")
        except Exception as ge:
            print(f"Notice: Voice gender detection error: {ge}")

    # Save Outputs
    base_name = os.path.splitext(audio_path)[0]
    custom_txt_path = f"{base_name}_pause_transcript.txt"
    srt_path = f"{base_name}.srt"
    gender_txt_path = f"{base_name}_gender.txt"
    html_preview_path = f"{base_name}_preview.html"

    # 1. General custom format (clean pause transcript, no gender tags)
    custom_blocks = [
        f"{seg['start_str']}–{seg['end_str']} | {seg['text']}"
        for seg in continuous_segments
    ]
    custom_content = "\n".join(custom_blocks) + "\n"

    with open(custom_txt_path, "w", encoding="utf-8") as f_custom:
        f_custom.write(custom_content)

    # 2. Standard continuous clean SRT format
    with open(srt_path, "w", encoding="utf-8") as f_srt:
        for idx, seg in enumerate(continuous_segments, 1):
            s_srt = format_timestamp_srt(seg["start_sec"])
            e_srt = format_timestamp_srt(seg["end_sec"])
            f_srt.write(f"{idx}\n{s_srt} --> {e_srt}\n{seg['text']}\n\n")

    # 3. Dedicated Male/Female Gender Timeline format (if gender detection was enabled)
    if detect_gender:
        gender_blocks = []
        for seg in continuous_segments:
            g = seg.get("gender", "Unknown")
            if g not in ["Male", "Female"]:
                g = "Unknown"
            gender_blocks.append(f"{seg['start_str']}–{seg['end_str']} | {g}")
        gender_content = "\n".join(gender_blocks) + "\n"

        with open(gender_txt_path, "w", encoding="utf-8") as f_gender:
            f_gender.write(gender_content)

    # 4. Optional Interactive HTML5 Synchronized Web Previewer
    if export_html:
        try:
            generate_interactive_preview(audio_path, continuous_segments, html_preview_path, overall_gender=overall_gender)
        except Exception as e:
            print(f"Notice: Could not generate HTML preview ({e})")

    print(f"\n=======================================================")
    print(f"DONE! Files successfully generated:")
    print(f"1. General Pause Transcript    : {custom_txt_path}")
    print(f"2. Subtitle File (SRT)         : {srt_path}")
    if detect_gender:
        print(f"3. Male/Female Gender Timeline : {gender_txt_path}")
    if export_html:
        print(f"4. Interactive Web Preview     : {html_preview_path}")
    print(f"=======================================================\n")

    # Preview
    print("--- Preview of generated transcript ---")
    for block in custom_blocks[:5]:
        print(block)
    if len(custom_blocks) > 5:
        print(f"... and {len(custom_blocks) - 5} more segments.")


def main():
    parser = argparse.ArgumentParser(description="Natural Pause-based Voiceover Transcriber")
    parser.add_argument("audio_path", help="Path to audio/video file (mp3, wav, mp4, etc.)")
    parser.add_argument("--model", default="base.en", help="Whisper model: base.en, small.en, medium.en, base (multilingual)")
    parser.add_argument("--device", default="auto", choices=["auto", "cpu", "cuda"], help="Compute device (auto, cpu, cuda)")
    parser.add_argument("--min-pause", type=float, default=0.22, help="Minimum silence pause in seconds to split (default: 0.22s = 220ms)")
    parser.add_argument("--punct-pause", type=float, default=0.08, help="Punctuation break pause threshold in seconds (default: 0.08s = 80ms)")
    parser.add_argument("--language", default="en", help="Language code (en, bn, auto)")
    parser.add_argument("--html", action="store_true", default=False, help="Generate optional interactive HTML5 synchronized web previewer")
    parser.add_argument("--gender", action="store_true", default=False, help="Detect speaker voice gender (Male / Female) per segment and tag transcript")

    args = parser.parse_args()
    transcribe_by_pause(
        audio_path=args.audio_path,
        model_size=args.model,
        device=args.device,
        min_pause=args.min_pause,
        punct_pause=args.punct_pause,
        language=args.language,
        export_html=args.html,
        detect_gender=args.gender
    )


if __name__ == "__main__":
    main()
