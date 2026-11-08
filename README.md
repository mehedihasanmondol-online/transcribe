# 🎙️ Natural Pause Transcriber

An intelligent, offline audio/video transcription tool designed specifically for voiceover workflows. Instead of creating arbitrary full-sentence blocks, it segments transcripts based on **natural voiceover pauses** and **punctuation breaks** (`.,!?`), providing exact millisecond timestamps.

---

## 🌟 Key Features
* **Natural Pause-Based Segmentation**: Splits speech at clause breath pauses (default $\ge 220\text{ ms}$) and punctuation breaks (default $\ge 80\text{ ms}$).
* **Voice Gender Detection (Male / Female)**: Intelligent acoustic fundamental frequency ($F_0$) pitch tracking to detect speaker gender for both the overall file and per-segment dialogues.
* **On-Demand Manual Export**:
  * **General Pause Transcript (TXT)**: Clean transcript without gender tags (`00:00–00:04 | Liverpool are preparing for another move,`).
  * **Male/Female Gender Timeline (TXT)**: Dedicated export mapping gender per segment (`00:00–00:08 | Male`, `00:08–00:09 | Female`).
  * **Standard SubRip (SRT)**: Clean subtitle file compatible with Premiere Pro, CapCut, DaVinci Resolve.
* **Modern GUI & Interactive Sync Preview**: 4 preview tabs, file drag-and-drop, real-time playback synchronization, audio seek bar, 1-second quick gender check, and interactive HTML5 web previewer.
* **100% Offline & Free**: Powered by Whisper, Silero VAD, and FFT autocorrelation. Runs fast on CPU (INT8) and GPU (NVIDIA CUDA).

---

## 🚀 Setup on Any New PC / Device (অন্য যেকোনো কম্পিউটারে সেটআপ)

If you clone or copy this repository to another computer, follow these simple steps:

### Windows:
1. Make sure **Python 3.10+** is installed ([python.org](https://www.python.org/downloads/)) and check `"Add Python to PATH"` during installation.
2. Double-click **`setup_environment.bat`** (It will automatically install all required libraries with the correct compatible versions).
3. That's it! Double-click **`Start_Transcriber_UI.bat`** or create a shortcut via **`Create_Desktop_Shortcut.bat`**.

### Manual / macOS / Linux:
```bash
# 1. Clone repository
git clone <your-repo-url>
cd <repo-folder>

# 2. (Optional) Create virtual environment
python -m venv venv
# On Windows: venv\Scripts\activate
# On Mac/Linux: source venv/bin/activate

# 3. Install requirements
pip install -r requirements.txt

# 4. Launch GUI
python gui_app.py
```

---

## 🖥️ How to Use (ব্যবহার করার নিয়ম)

### Method 1: Graphical Desktop App (GUI)
1. Launch via **`Start_Transcriber_UI.bat`** (or desktop shortcut).
2. Drag & Drop your voiceover file (`.mp3`, `.wav`, `.m4a`, `.mp4`, `.mkv`) into the window.
3. Adjust pause sliders if needed (Default: Silence = `220ms`, Punctuation = `80ms`).
4. Click **`Start Transcription`**.
5. Copy or export your `.txt` and `.srt` files.

### Method 2: Instant Drag-and-Drop Batch File
1. Simply drag any audio or video file onto **`transcribe_drag_and_drop.bat`**.
2. The transcript and SRT files will automatically generate in the same folder as your audio.

### Method 3: Command Line (CLI)
```bash
# Basic run with English Base model
python pause_transcribe.py "voiceover.mp3"

# Fine-tune pause sensitivity (e.g. 180ms silence, 60ms punctuation)
python pause_transcribe.py "voiceover.mp3" --min-pause 0.18 --punct-pause 0.06

# Use higher accuracy Small model
python pause_transcribe.py "voiceover.mp3" --model small.en

# Multilingual / Bengali transcription
python pause_transcribe.py "bangla_audio.mp3" --model base --language bn
```

---

## 📦 Project Structure

```text
├── .gitignore                     # Production Git ignore rules
├── requirements.txt               # Pinned dependencies (including PyAV, faster-whisper, scipy)
├── setup_environment.bat          # 1-click auto-installer for Windows
├── setup_environment.sh           # Setup script for Mac / Linux
├── gui_app.py                     # Modern CustomTkinter graphical desktop app
├── gender_detector.py             # Acoustic pitch & speaker gender identification engine
├── pause_transcribe.py            # Core engine with word-level pause detection
├── preview_generator.py           # HTML5 interactive audio-sync previewer
├── Start_Transcriber_UI.bat       # Launcher with console output
├── Start_Transcriber_UI_Silent.vbs# Silent launcher (no black CMD window)
├── Create_Desktop_Shortcut.bat    # Generates a Desktop shortcut icon
└── transcribe_drag_and_drop.bat   # Drag-and-drop batch script
```

---

## 🔧 Technical Notes
* **PyAV Compatibility**: Uses `av<14` to avoid `metadata_errors` deprecation in newer PyAV releases.
* **Low VRAM & CPU Optimization**: Default execution uses `int8` quantization, ensuring rock-solid operation on systems with low VRAM (e.g. GTX 1050 2GB) or CPU-only setups.
