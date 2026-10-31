"""
Pause-based Voiceover Transcription Tool
Splits transcription based on natural voiceover pauses and punctuation breaks (. , ! ?)
Outputs both custom timestamped format (00:00-00:02 | Text) and standard SRT / TXT.
"""

import sys
import os
import argparse
from datetime import timedelta

def format_timestamp_short(seconds: float) -> str:
    """Formats seconds to MM:SS"""
    td = timedelta(seconds=seconds)
    total_seconds = int(td.total_seconds())
    minutes = total_seconds // 60
    secs = total_seconds % 60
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
    language: str = "en"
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
        # GTX 1050 has 2GB VRAM - INT8 on CPU is rock-solid and fast without OOM risk
        # or float16 on cuda if possible
        chosen_device = "cpu"
        compute_type = "int8"
    
    model = WhisperModel(model_size, device=chosen_device, compute_type=compute_type)

    print(f"[2/4] Transcribing '{os.path.basename(audio_path)}' with word-level timestamps...")
    # Vad filter helps filter out non-speech silence blocks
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

    # Flatten all words with accurate timestamps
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

    # Group words into segments based on pauses and punctuation
    pause_segments = []
    current_segment_words = []
    current_start = all_words[0]["start"]

    punctuation_marks = (",", ".", "!", "?", ";", ":", "-", "—")

    for i, w in enumerate(all_words):
        current_segment_words.append(w["word"])
        
        # Check if this word should terminate the segment
        is_last_word = (i == len(all_words) - 1)
        
        if is_last_word:
            pause_segments.append({
                "start": current_start,
                "end": w["end"],
                "text": " ".join(current_segment_words)
            })
            break

        next_w = all_words[i + 1]
        gap = max(0.0, next_w["start"] - w["end"])
        ends_with_punct = any(w["word"].endswith(p) for p in punctuation_marks)

        # Trigger split condition:
        # 1. Punctuation break (. , ! ?) with minimal pause (>= punct_pause, e.g. 0.08s)
        # 2. Natural silence pause >= min_pause (e.g. 0.22s)
        should_split = False
        if ends_with_punct and gap >= punct_pause:
            should_split = True
        elif gap >= min_pause:
            should_split = True

        if should_split:
            pause_segments.append({
                "start": current_start,
                "end": w["end"],
                "text": " ".join(current_segment_words)
            })
            current_segment_words = []
            current_start = next_w["start"]

    print(f"[4/4] Generated {len(pause_segments)} pause-based segments.")

    # Save Outputs
    base_name = os.path.splitext(audio_path)[0]
    custom_txt_path = f"{base_name}_pause_transcript.txt"
    srt_path = f"{base_name}.srt"

    # 1. Custom format: 00:00–00:02 | Liverpool are preparing for another move
    with open(custom_txt_path, "w", encoding="utf-8") as f_custom:
        for seg in pause_segments:
            s_str = format_timestamp_short(seg["start"])
            e_str = format_timestamp_short(seg["end"])
            line = f"{s_str}–{e_str} | {seg['text']}"
            f_custom.write(line + "\n")

    # 2. Standard SRT format
    with open(srt_path, "w", encoding="utf-8") as f_srt:
        for idx, seg in enumerate(pause_segments, 1):
            s_srt = format_timestamp_srt(seg["start"])
            e_srt = format_timestamp_srt(seg["end"])
            f_srt.write(f"{idx}\n{s_srt} --> {e_srt}\n{seg['text']}\n\n")

    print(f"\n=======================================================")
    print(f"DONE! Files successfully generated:")
    print(f"1. Custom Format (Pause-based) : {custom_txt_path}")
    print(f"2. Subtitle File (SRT)         : {srt_path}")
    print(f"=======================================================\n")

    # Preview first 8 lines
    print("--- Preview of generated transcript ---")
    for seg in pause_segments[:8]:
        s_str = format_timestamp_short(seg["start"])
        e_str = format_timestamp_short(seg["end"])
        print(f"{s_str}–{e_str} | {seg['text']}")
    if len(pause_segments) > 8:
        print(f"... and {len(pause_segments) - 8} more segments.")

def main():
    parser = argparse.ArgumentParser(description="Natural Pause-based Voiceover Transcriber")
    parser.add_argument("audio_path", help="Path to audio/video file (mp3, wav, mp4, etc.)")
    parser.add_argument("--model", default="base.en", help="Whisper model: base.en, small.en, medium.en, base (multilingual)")
    parser.add_argument("--device", default="auto", choices=["auto", "cpu", "cuda"], help="Compute device (auto, cpu, cuda)")
    parser.add_argument("--min-pause", type=float, default=0.22, help="Minimum silence pause in seconds to split (default: 0.22s = 220ms)")
    parser.add_argument("--punct-pause", type=float, default=0.08, help="Punctuation break pause threshold in seconds (default: 0.08s = 80ms)")
    parser.add_argument("--language", default="en", help="Language code (en, bn, auto)")

    args = parser.parse_args()
    transcribe_by_pause(
        audio_path=args.audio_path,
        model_size=args.model,
        device=args.device,
        min_pause=args.min_pause,
        punct_pause=args.punct_pause,
        language=args.language
    )

if __name__ == "__main__":
    main()
