import os
import sys
import threading
import platform
import subprocess
import tempfile
import webbrowser
from datetime import timedelta
import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk
import av
import pygame

try:
    import windnd
    HAS_WINDND = True
except (ImportError, Exception):
    windnd = None
    HAS_WINDND = False

from faster_whisper import WhisperModel
from preview_generator import generate_interactive_preview
from gender_detector import detect_gender_for_segments, analyze_audio_gender

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

# Initialize Pygame audio mixer safely
try:
    pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
except Exception as e:
    print(f"Notice: pygame.mixer.init() failed: {e}")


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


class PauseTranscriberApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Voiceover Natural Pause Transcriber & Audio Sync Previewer")
        self.geometry("1060x800")
        self.minsize(920, 680)

        self.selected_file_path = ""
        self.playback_audio_file = ""
        self.audio_duration = 0.0
        self.audio_start_offset = 0.0
        self.is_playing = False
        self.is_user_dragging_slider = False
        self.current_active_seg_idx = -1

        self.is_transcribing = False
        self.generated_custom_text = ""
        self.generated_srt_text = ""
        self.generated_gender_text = ""
        self.last_continuous_segments = []
        self.last_overall_gender = None
        self.segment_card_widgets = []
        self.last_saved_dir = os.path.dirname(os.path.abspath(__file__))

        self._build_ui()
        self._setup_drag_and_drop()

        # Start background timer for UI audio sync updates
        self._poll_playback_timer()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self):
        # Header
        header_frame = ctk.CTkFrame(self, fg_color="transparent")
        header_frame.pack(fill="x", padx=20, pady=(15, 8))

        title_label = ctk.CTkLabel(
            header_frame,
            text="🎙️ Natural Pause Transcriber",
            font=ctk.CTkFont(size=22, weight="bold")
        )
        title_label.pack(side="left")

        subtitle_label = ctk.CTkLabel(
            header_frame,
            text="Real-Time Audio Sync & Verification Previewer",
            font=ctk.CTkFont(size=12),
            text_color="gray70"
        )
        subtitle_label.pack(side="left", padx=15, pady=(5, 0))

        # Main Layout: Left controls / Right preview
        main_container = ctk.CTkFrame(self, fg_color="transparent")
        main_container.pack(fill="both", expand=True, padx=20, pady=5)
        main_container.grid_columnconfigure(0, weight=4)
        main_container.grid_columnconfigure(1, weight=7)
        main_container.grid_rowconfigure(0, weight=1)

        # ================= LEFT PANEL =================
        left_panel = ctk.CTkScrollableFrame(main_container, label_text="Configuration")
        left_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 10), pady=0)

        # File Drop / Picker Area
        self.drop_frame = ctk.CTkFrame(left_panel, fg_color=("gray85", "gray20"), corner_radius=10, border_width=1, border_color="gray40")
        self.drop_frame.pack(fill="x", padx=10, pady=10)

        self.drop_label = ctk.CTkLabel(
            self.drop_frame,
            text="📂 Drag & Drop Audio/Video File Here\nor Click Browse",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=("gray20", "gray85"),
            justify="center"
        )
        self.drop_label.pack(pady=(16, 8))

        self.file_path_label = ctk.CTkLabel(
            self.drop_frame,
            text="No file selected",
            font=ctk.CTkFont(size=11),
            text_color="gray60",
            wraplength=280
        )
        self.file_path_label.pack(pady=(0, 8), padx=10)

        browse_btn = ctk.CTkButton(
            self.drop_frame,
            text="Browse File",
            command=self._browse_file,
            height=30,
            width=120
        )
        browse_btn.pack(pady=(0, 15))

        # Pause Settings
        settings_label = ctk.CTkLabel(
            left_panel,
            text="Pause Sensitivity Settings",
            font=ctk.CTkFont(size=14, weight="bold")
        )
        settings_label.pack(anchor="w", padx=10, pady=(10, 5))

        # Silence Pause Slider
        self.silence_slider_label = ctk.CTkLabel(
            left_panel,
            text="Natural Silence Pause: 220 ms",
            font=ctk.CTkFont(size=12)
        )
        self.silence_slider_label.pack(anchor="w", padx=10, pady=(5, 0))

        self.silence_slider = ctk.CTkSlider(
            left_panel,
            from_=100,
            to=600,
            number_of_steps=50,
            command=self._on_silence_slider_change
        )
        self.silence_slider.set(220)
        self.silence_slider.pack(fill="x", padx=10, pady=(2, 10))

        # Punctuation Pause Slider
        self.punct_slider_label = ctk.CTkLabel(
            left_panel,
            text="Punctuation Break Pause: 80 ms",
            font=ctk.CTkFont(size=12)
        )
        self.punct_slider_label.pack(anchor="w", padx=10, pady=(5, 0))

        self.punct_slider = ctk.CTkSlider(
            left_panel,
            from_=40,
            to=300,
            number_of_steps=26,
            command=self._on_punct_slider_change
        )
        self.punct_slider.set(80)
        self.punct_slider.pack(fill="x", padx=10, pady=(2, 15))

        # Whisper Model Options
        model_label = ctk.CTkLabel(
            left_panel,
            text="Whisper Model",
            font=ctk.CTkFont(size=13, weight="bold")
        )
        model_label.pack(anchor="w", padx=10, pady=(5, 2))

        self.model_combo = ctk.CTkComboBox(
            left_panel,
            values=[
                "base.en (Fast - Recommended)",
                "small.en (High Accuracy)",
                "base (Multilingual / Bengali)",
                "small (Multilingual / Bengali)"
            ]
        )
        self.model_combo.set("base.en (Fast - Recommended)")
        self.model_combo.pack(fill="x", padx=10, pady=(0, 10))

        # Language Selection
        lang_label = ctk.CTkLabel(
            left_panel,
            text="Audio Language",
            font=ctk.CTkFont(size=13, weight="bold")
        )
        lang_label.pack(anchor="w", padx=10, pady=(5, 2))

        self.lang_combo = ctk.CTkComboBox(
            left_panel,
            values=["English (en)", "Bengali (bn)", "Auto Detect"]
        )
        self.lang_combo.set("English (en)")
        self.lang_combo.pack(fill="x", padx=10, pady=(0, 15))

        # Device Selection
        device_label = ctk.CTkLabel(
            left_panel,
            text="Compute Device",
            font=ctk.CTkFont(size=13, weight="bold")
        )
        device_label.pack(anchor="w", padx=10, pady=(5, 2))

        self.device_combo = ctk.CTkComboBox(
            left_panel,
            values=["CPU (Fast INT8 - Highly Stable)", "GPU (CUDA - Auto fallback)"]
        )
        self.device_combo.set("CPU (Fast INT8 - Highly Stable)")
        self.device_combo.pack(fill="x", padx=10, pady=(0, 12))

        # Voice Gender Detection Options
        gender_label = ctk.CTkLabel(
            left_panel,
            text="Voice Gender Detection",
            font=ctk.CTkFont(size=13, weight="bold")
        )
        gender_label.pack(anchor="w", padx=10, pady=(6, 2))

        self.detect_gender_var = ctk.BooleanVar(value=True)
        self.detect_gender_check = ctk.CTkCheckBox(
            left_panel,
            text="Detect Voice Gender (Male / Female)",
            variable=self.detect_gender_var,
            font=ctk.CTkFont(size=12, weight="bold")
        )
        self.detect_gender_check.pack(anchor="w", padx=10, pady=(2, 6))

        self.quick_gender_btn = ctk.CTkButton(
            left_panel,
            text="⚡ Quick Gender Check (1s)",
            command=self._start_quick_gender_check,
            font=ctk.CTkFont(size=12),
            height=28,
            fg_color="#334155",
            hover_color="#475569"
        )
        self.quick_gender_btn.pack(fill="x", padx=10, pady=(0, 16))

        # Action Button
        self.transcribe_btn = ctk.CTkButton(
            left_panel,
            text="🚀 Start Transcription",
            command=self._start_transcription_thread,
            font=ctk.CTkFont(size=15, weight="bold"),
            height=44,
            fg_color="#2563EB",
            hover_color="#1D4ED8"
        )
        self.transcribe_btn.pack(fill="x", padx=10, pady=(5, 10))

        self.progress_bar = ctk.CTkProgressBar(left_panel, mode="indeterminate")
        self.progress_bar.pack(fill="x", padx=10, pady=(0, 5))
        self.progress_bar.pack_forget()

        self.status_label = ctk.CTkLabel(
            left_panel,
            text="Ready",
            font=ctk.CTkFont(size=12),
            text_color="gray70"
        )
        self.status_label.pack(padx=10, pady=(0, 10))

        # ================= RIGHT PANEL =================
        right_panel = ctk.CTkFrame(main_container)
        right_panel.grid(row=0, column=1, sticky="nsew", padx=(10, 0), pady=0)

        # ----------------- NATIVE AUDIO PLAYER BAR -----------------
        player_card = ctk.CTkFrame(right_panel, fg_color=("gray90", "#1E293B"), corner_radius=10)
        player_card.pack(fill="x", padx=10, pady=(10, 5))

        player_row = ctk.CTkFrame(player_card, fg_color="transparent")
        player_row.pack(fill="x", padx=12, pady=10)

        self.play_btn = ctk.CTkButton(
            player_row,
            text="▶ Play",
            command=self._toggle_audio_play,
            width=80,
            height=32,
            font=ctk.CTkFont(weight="bold"),
            fg_color="#2563EB",
            hover_color="#1D4ED8"
        )
        self.play_btn.pack(side="left", padx=(0, 8))

        self.stop_btn = ctk.CTkButton(
            player_row,
            text="⏹ Stop",
            command=self._stop_audio,
            width=65,
            height=32,
            fg_color="gray35",
            hover_color="gray45"
        )
        self.stop_btn.pack(side="left", padx=(0, 12))

        self.seek_slider = ctk.CTkSlider(
            player_row,
            from_=0,
            to=100,
            command=self._on_seek_slider_change
        )
        self.seek_slider.set(0)
        self.seek_slider.pack(side="left", fill="x", expand=True, padx=(0, 12))
        self.seek_slider.bind("<ButtonRelease-1>", self._on_seek_slider_release)

        self.player_time_label = ctk.CTkLabel(
            player_row,
            text="00:00 / 00:00",
            font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
            text_color="gray70"
        )
        self.player_time_label.pack(side="right")

        # ----------------- PREVIEW & OUTPUT TABS -----------------
        self.tabview = ctk.CTkTabview(right_panel)
        self.tabview.pack(fill="both", expand=True, padx=10, pady=(5, 10))

        tab_sync = self.tabview.add("🎧 Live Sync Preview")
        tab_custom = self.tabview.add("📄 Custom Format (TXT)")
        tab_srt = self.tabview.add("🎬 SRT Subtitle")
        tab_gender = self.tabview.add("👥 Gender Timeline (TXT)")

        # --- TAB 1: Live Interactive Sync Segment Cards ---
        self.sync_scroll_frame = ctk.CTkScrollableFrame(tab_sync, label_text="Click any segment or timestamp to listen and verify")
        self.sync_scroll_frame.pack(fill="both", expand=True, padx=5, pady=5)

        self.sync_empty_label = ctk.CTkLabel(
            self.sync_scroll_frame,
            text="💡 Transcribe an audio file to see interactive synchronized segments here.\nAs audio plays, the active segment highlights in real-time!",
            font=ctk.CTkFont(size=13),
            text_color="gray60",
            justify="center"
        )
        self.sync_empty_label.pack(pady=40)

        # --- TAB 2: Custom Textbox ---
        self.custom_textbox = ctk.CTkTextbox(tab_custom, font=ctk.CTkFont(family="Consolas", size=13), wrap="none")
        self.custom_textbox.pack(fill="both", expand=True, padx=5, pady=5)
        placeholder_text = (
            "Transcribed pause-based segments will appear here...\n\n"
            "Format:\n"
            "00:00–00:04 | Liverpool are preparing for another move,\n"
            "00:04–00:12 | in the upcoming transfer window,\n"
            "00:12–00:22 | but there is a problem.\n"
            "00:22–00:28 | and one name stands out."
        )
        self.custom_textbox.insert("1.0", placeholder_text)

        # --- TAB 3: SRT Textbox ---
        self.srt_textbox = ctk.CTkTextbox(tab_srt, font=ctk.CTkFont(family="Consolas", size=13), wrap="none")
        self.srt_textbox.pack(fill="both", expand=True, padx=5, pady=5)
        self.srt_textbox.insert("1.0", "SRT subtitle content will appear here...")

        # --- TAB 4: Gender Timeline Textbox ---
        self.gender_textbox = ctk.CTkTextbox(tab_gender, font=ctk.CTkFont(family="Consolas", size=13), wrap="none")
        self.gender_textbox.pack(fill="both", expand=True, padx=5, pady=5)
        placeholder_gender_text = (
            "Male/Female gender timeline will appear here...\n\n"
            "Format:\n"
            "00:00–00:08 | Male\n"
            "00:08–00:09 | Female\n"
            "00:09–00:18 | Male\n"
            "00:18–00:20 | Female"
        )
        self.gender_textbox.insert("1.0", placeholder_gender_text)

        # Action Buttons below preview
        btn_bar = ctk.CTkFrame(right_panel, fg_color="transparent")
        btn_bar.pack(fill="x", padx=10, pady=(0, 10))

        copy_btn = ctk.CTkButton(
            btn_bar,
            text="📋 Copy Text",
            command=self._copy_to_clipboard,
            width=90,
            height=34
        )
        copy_btn.pack(side="left", padx=(0, 4))

        save_txt_btn = ctk.CTkButton(
            btn_bar,
            text="💾 Save TXT",
            command=self._save_txt_file,
            width=88,
            height=34
        )
        save_txt_btn.pack(side="left", padx=4)

        save_srt_btn = ctk.CTkButton(
            btn_bar,
            text="💾 Save SRT",
            command=self._save_srt_file,
            width=88,
            height=34
        )
        save_srt_btn.pack(side="left", padx=4)

        save_gender_btn = ctk.CTkButton(
            btn_bar,
            text="👥 Save Gender TXT",
            command=self._save_gender_txt_file,
            width=135,
            height=34,
            fg_color="#4F46E5",
            hover_color="#4338CA"
        )
        save_gender_btn.pack(side="left", padx=4)

        web_btn = ctk.CTkButton(
            btn_bar,
            text="🌐 Web Preview",
            command=self._open_sync_previewer,
            width=105,
            height=34,
            fg_color="#0D9488",
            hover_color="#0F766E"
        )
        web_btn.pack(side="left", padx=4)

        open_folder_btn = ctk.CTkButton(
            btn_bar,
            text="📁 Open Folder",
            command=self._open_output_folder,
            width=95,
            height=34,
            fg_color="gray30",
            hover_color="gray40"
        )
        open_folder_btn.pack(side="right", padx=(4, 0))

    def _setup_drag_and_drop(self):
        if HAS_WINDND and sys.platform == "win32":
            try:
                windnd.hook_dropfiles(self, func=self._on_drop_files)
            except Exception as e:
                print(f"Warning: Drag-and-drop hook failed: {e}")

    def _on_drop_files(self, files):
        if files:
            file_path = files[0].decode("utf-8", errors="ignore") if isinstance(files[0], bytes) else str(files[0])
            self._set_selected_file(file_path)

    def _browse_file(self):
        filetypes = [
            ("Audio / Video Files", "*.mp3 *.wav *.m4a *.aac *.flac *.ogg *.mp4 *.mkv *.mov *.avi"),
            ("Audio Files", "*.mp3 *.wav *.m4a *.aac *.flac *.ogg"),
            ("Video Files", "*.mp4 *.mkv *.mov *.avi"),
            ("All Files", "*.*")
        ]
        selected = filedialog.askopenfilename(title="Select Voiceover Audio/Video File", filetypes=filetypes)
        if selected:
            self._set_selected_file(selected)

    def _set_selected_file(self, file_path):
        if os.path.exists(file_path):
            self.selected_file_path = file_path
            filename = os.path.basename(file_path)
            self.file_path_label.configure(text=f"Selected: {filename}")
            self.drop_label.configure(text=f"✅ {filename}\n(Ready to Transcribe)")
            self.status_label.configure(text=f"Loaded: {filename}")
            self.last_saved_dir = os.path.dirname(os.path.abspath(file_path))

            # Prepare audio for instant playback
            self._prepare_audio(file_path)
        else:
            messagebox.showerror("File Error", f"Cannot find file:\n{file_path}")

    def _prepare_audio(self, file_path):
        """Prepares audio for playback using pygame with ffmpeg/av format fallback."""
        try:
            # Measure duration with PyAV
            with av.open(file_path) as container:
                self.audio_duration = float(container.duration) / av.time_base if container.duration else 0.0
        except Exception:
            self.audio_duration = 0.0

        ext = os.path.splitext(file_path)[1].lower()
        if ext in [".wav", ".mp3", ".ogg"]:
            self.playback_audio_file = file_path
        else:
            # Convert video or m4a audio stream to temporary WAV for pygame
            cache_wav = os.path.join(tempfile.gettempdir(), f"cache_{os.path.basename(file_path)}.wav")
            if not os.path.exists(cache_wav) or os.path.getsize(cache_wav) == 0:
                try:
                    subprocess.run(
                        ["ffmpeg", "-y", "-i", file_path, "-vn", "-ar", "44100", "-ac", "2", cache_wav],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL
                    )
                except Exception:
                    pass
            self.playback_audio_file = cache_wav if os.path.exists(cache_wav) else file_path

        # Setup seek slider
        self.seek_slider.configure(to=max(1.0, self.audio_duration))
        self.seek_slider.set(0)
        self.player_time_label.configure(text=f"00:00 / {format_timestamp_short(self.audio_duration)}")

        try:
            pygame.mixer.music.load(self.playback_audio_file)
        except Exception as e:
            print(f"Notice: pygame.mixer.music.load() failed: {e}")

    # ================= AUDIO PLAYER & SYNC CONTROLS =================
    def _toggle_audio_play(self):
        if not self.playback_audio_file:
            if self.selected_file_path:
                self._prepare_audio(self.selected_file_path)
            else:
                messagebox.showwarning("No Audio", "Please select an audio file first!")
                return

        if self.is_playing:
            self._pause_audio()
        else:
            self._play_audio(start_sec=self.audio_start_offset)

    def _play_audio(self, start_sec: float = 0.0):
        try:
            if start_sec >= self.audio_duration and self.audio_duration > 0:
                start_sec = 0.0

            self.audio_start_offset = max(0.0, start_sec)
            pygame.mixer.music.load(self.playback_audio_file)
            pygame.mixer.music.play(start=self.audio_start_offset)
            self.is_playing = True
            self.play_btn.configure(text="⏸ Pause", fg_color="#EAB308", hover_color="#CA8A04")
        except Exception as e:
            print(f"Play error: {e}")

    def _pause_audio(self):
        try:
            if self.is_playing:
                pos_ms = pygame.mixer.music.get_pos()
                if pos_ms >= 0:
                    self.audio_start_offset += (pos_ms / 1000.0)
                pygame.mixer.music.pause()
                self.is_playing = False
                self.play_btn.configure(text="▶ Play", fg_color="#2563EB", hover_color="#1D4ED8")
        except Exception as e:
            print(f"Pause error: {e}")

    def _stop_audio(self):
        try:
            pygame.mixer.music.stop()
            self.is_playing = False
            self.audio_start_offset = 0.0
            self.play_btn.configure(text="▶ Play", fg_color="#2563EB", hover_color="#1D4ED8")
            self.seek_slider.set(0)
            self.player_time_label.configure(text=f"00:00 / {format_timestamp_short(self.audio_duration)}")
            self._clear_active_highlight()
        except Exception as e:
            print(f"Stop error: {e}")

    def _seek_to(self, seconds: float):
        """Seeks playback to exact second and plays immediately."""
        self.audio_start_offset = max(0.0, seconds)
        self.seek_slider.set(self.audio_start_offset)
        self._play_audio(start_sec=self.audio_start_offset)

    def _on_seek_slider_change(self, val):
        self.is_user_dragging_slider = True
        self.player_time_label.configure(text=f"{format_timestamp_short(val)} / {format_timestamp_short(self.audio_duration)}")

    def _on_seek_slider_release(self, event):
        val = self.seek_slider.get()
        self.is_user_dragging_slider = False
        self._seek_to(val)

    def _poll_playback_timer(self):
        """Runs every 40ms to track playback position and sync UI highlight."""
        if self.is_playing:
            pos_ms = pygame.mixer.music.get_pos()
            if pos_ms >= 0:
                current_time = self.audio_start_offset + (pos_ms / 1000.0)
                if self.audio_duration > 0 and current_time >= self.audio_duration:
                    self._stop_audio()
                else:
                    if not self.is_user_dragging_slider:
                        self.seek_slider.set(current_time)
                        self.player_time_label.configure(text=f"{format_timestamp_short(current_time)} / {format_timestamp_short(self.audio_duration)}")
                    self._update_sync_highlight(current_time)
            elif not pygame.mixer.music.get_busy():
                self._stop_audio()

        self.after(40, self._poll_playback_timer)

    def _update_sync_highlight(self, current_time: float):
        if not self.last_continuous_segments:
            return

        found_idx = -1
        for idx, seg in enumerate(self.last_continuous_segments):
            if seg["start_sec"] <= current_time < seg["end_sec"]:
                found_idx = idx
                break

        if found_idx != -1 and found_idx != self.current_active_seg_idx:
            # Clear old active
            if 0 <= self.current_active_seg_idx < len(self.segment_card_widgets):
                old_card = self.segment_card_widgets[self.current_active_seg_idx]
                old_card.configure(fg_color=("gray90", "#1E293B"), border_width=1, border_color="gray30")

            # Set new active
            if found_idx < len(self.segment_card_widgets):
                new_card = self.segment_card_widgets[found_idx]
                new_card.configure(fg_color="#1E3A8A", border_width=2, border_color="#3B82F6")

                # Auto-scroll so active card is visible
                try:
                    total_cards = len(self.segment_card_widgets)
                    fraction = max(0.0, min(1.0, found_idx / max(1, total_cards)))
                    self.sync_scroll_frame._parent_canvas.yview_moveto(fraction)
                except Exception:
                    pass

            self.current_active_seg_idx = found_idx

    def _clear_active_highlight(self):
        if 0 <= self.current_active_seg_idx < len(self.segment_card_widgets):
            old_card = self.segment_card_widgets[self.current_active_seg_idx]
            old_card.configure(fg_color=("gray90", "#1E293B"), border_width=1, border_color="gray30")
        self.current_active_seg_idx = -1

    def _render_sync_segment_cards(self, segments):
        """Renders interactive segment cards in the Live Sync Preview tab."""
        # Clear existing cards
        for widget in self.sync_scroll_frame.winfo_children():
            widget.destroy()

        self.segment_card_widgets = []
        self.current_active_seg_idx = -1

        if not segments:
            self.sync_empty_label = ctk.CTkLabel(
                self.sync_scroll_frame,
                text="No speech segments detected.",
                font=ctk.CTkFont(size=13),
                text_color="gray60"
            )
            self.sync_empty_label.pack(pady=40)
            return

        # Overall Voice Gender Summary Banner
        if self.last_overall_gender and self.last_overall_gender.get("gender") in ["Male", "Female"]:
            og = self.last_overall_gender
            g_name = og["gender"]
            icon = "👨" if g_name == "Male" else "👩"
            conf = int(og.get("confidence", 0) * 100)
            pitch = og.get("pitch_hz", 0)
            banner_bg = ("#DBEAFE", "#1E3A8A") if g_name == "Male" else ("#FCE7F3", "#831843")
            banner_text_color = ("#1E40AF", "#DBEAFE") if g_name == "Male" else ("#9D174D", "#FCE7F3")

            banner = ctk.CTkFrame(self.sync_scroll_frame, fg_color=banner_bg, corner_radius=8)
            banner.pack(fill="x", padx=6, pady=(4, 8))

            banner_lbl = ctk.CTkLabel(
                banner,
                text=f"🎙️ Detected Voice: {icon} {g_name} ({conf}% confidence • {pitch} Hz)   |   Male Segments: {og.get('male_segments', 0)}   •   Female Segments: {og.get('female_segments', 0)}",
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=banner_text_color
            )
            banner_lbl.pack(padx=12, pady=7)

        for idx, seg in enumerate(segments):
            start_sec = seg["start_sec"]
            end_sec = seg["end_sec"]
            start_str = seg["start_str"]
            end_str = seg["end_str"]
            text = seg["text"]
            duration = end_sec - start_sec

            card = ctk.CTkFrame(
                self.sync_scroll_frame,
                fg_color=("gray90", "#1E293B"),
                border_width=1,
                border_color="gray30",
                corner_radius=8
            )
            card.pack(fill="x", padx=6, pady=4)

            # Card Header row (Play button, timestamp, duration)
            top_row = ctk.CTkFrame(card, fg_color="transparent")
            top_row.pack(fill="x", padx=10, pady=(8, 4))

            play_seg_btn = ctk.CTkButton(
                top_row,
                text=f"▶ {start_str}–{end_str}",
                command=lambda s=start_sec: self._seek_to(s),
                width=110,
                height=26,
                font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
                fg_color="#0284C7",
                hover_color="#0369A1"
            )
            play_seg_btn.pack(side="left")

            gender = seg.get("gender")
            if gender in ["Male", "Female"]:
                g_icon = "👨" if gender == "Male" else "👩"
                g_conf = int(seg.get("gender_confidence", 0) * 100)
                g_pitch = seg.get("pitch_hz", 0)
                g_bg = ("#BFDBFE", "#1E40AF") if gender == "Male" else ("#FBCFE8", "#9D174D")
                g_fg = ("#1E3A8A", "#FFFFFF") if gender == "Male" else ("#831843", "#FFFFFF")

                gender_badge = ctk.CTkLabel(
                    top_row,
                    text=f"{g_icon} {gender} ({g_conf}% | {g_pitch}Hz)",
                    font=ctk.CTkFont(size=11, weight="bold"),
                    fg_color=g_bg,
                    text_color=g_fg,
                    corner_radius=6,
                    padx=7,
                    pady=2
                )
                gender_badge.pack(side="left", padx=8)

            dur_label = ctk.CTkLabel(
                top_row,
                text=f"{duration}s duration",
                font=ctk.CTkFont(size=11),
                text_color="gray60"
            )
            dur_label.pack(side="right")

            # Card Text row
            text_label = ctk.CTkLabel(
                card,
                text=text,
                font=ctk.CTkFont(size=13, weight="normal"),
                wraplength=520,
                justify="left"
            )
            text_label.pack(anchor="w", padx=12, pady=(0, 10))

            self.segment_card_widgets.append(card)

    # ================= CONFIGURATION & TRANSCRIPTION =================
    def _on_gender_toggle(self):
        if self.detect_gender_var.get():
            self.tag_subtitles_check.configure(state="normal")
        else:
            self.tag_subtitles_check.configure(state="disabled")

    def _start_quick_gender_check(self):
        if not self.selected_file_path:
            messagebox.showwarning("No File", "Please select or drag-and-drop an audio/video file first!")
            return

        self.status_label.configure(text="Analyzing voice pitch & gender...")
        self.quick_gender_btn.configure(state="disabled", text="⏳ Checking...")

        def _worker():
            try:
                res = analyze_audio_gender(self.selected_file_path)
                g = res["gender"]
                c = int(res["confidence"] * 100)
                p = res["pitch_hz"]
                icon = "👨" if g == "Male" else ("👩" if g == "Female" else "❓")

                def _done():
                    self.quick_gender_btn.configure(state="normal", text="⚡ Quick Gender Check (1s)")
                    status_text = f"Result: {icon} {g} ({c}% confidence, {p} Hz)"
                    self.status_label.configure(text=status_text)
                    messagebox.showinfo(
                        "Voice Gender Analysis",
                        f"Detected Voice: {icon} {g}\n\n"
                        f"Confidence: {c}%\n"
                        f"Median Pitch: {p} Hz\n"
                        f"Voiced Speech Frames: {res.get('voiced_frames', 0)}"
                    )
                self.after(0, _done)
            except Exception as e:
                def _err():
                    self.quick_gender_btn.configure(state="normal", text="⚡ Quick Gender Check (1s)")
                    self.status_label.configure(text="Gender check failed")
                    messagebox.showerror("Error", f"Failed to analyze voice:\n{e}")
                self.after(0, _err)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_silence_slider_change(self, val):
        self.silence_slider_label.configure(text=f"Natural Silence Pause: {int(val)} ms")

    def _on_punct_slider_change(self, val):
        self.punct_slider_label.configure(text=f"Punctuation Break Pause: {int(val)} ms")

    def _start_transcription_thread(self):
        if not self.selected_file_path:
            messagebox.showwarning("No File", "Please select or drag-and-drop an audio/video file first!")
            return

        if self.is_transcribing:
            return

        self._stop_audio()
        self.is_transcribing = True
        self.transcribe_btn.configure(state="disabled", text="⏳ Transcribing...")
        self.progress_bar.pack(fill="x", padx=10, pady=(0, 5))
        self.progress_bar.start()
        self.status_label.configure(text="Loading Whisper model...")

        thread = threading.Thread(target=self._run_transcription_worker, daemon=True)
        thread.start()

    def _run_transcription_worker(self):
        try:
            model_text = self.model_combo.get()
            if "small.en" in model_text:
                model_name = "small.en"
            elif "base.en" in model_text:
                model_name = "base.en"
            elif "small" in model_text:
                model_name = "small"
            else:
                model_name = "base"

            lang_text = self.lang_combo.get()
            if "English" in lang_text:
                lang_code = "en"
            elif "Bengali" in lang_text:
                lang_code = "bn"
            else:
                lang_code = None

            device_text = self.device_combo.get()
            device = "cpu"
            compute_type = "int8"
            if "GPU" in device_text:
                device = "cuda"
                compute_type = "float16"

            min_pause_sec = self.silence_slider.get() / 1000.0
            punct_pause_sec = self.punct_slider.get() / 1000.0

            self._update_status(f"Loading '{model_name}' on {device.upper()}...")

            try:
                model = WhisperModel(model_name, device=device, compute_type=compute_type)
            except Exception as e:
                if device == "cuda":
                    self._update_status("CUDA unavailable, switching to CPU...")
                    model = WhisperModel(model_name, device="cpu", compute_type="int8")
                else:
                    raise e

            self._update_status("Transcribing speech with word-level timestamps...")
            vad_parameters = {
                "min_silence_duration_ms": int(min_pause_sec * 1000),
                "speech_pad_ms": 100
            }

            segments, info = model.transcribe(
                self.selected_file_path,
                word_timestamps=True,
                vad_filter=True,
                vad_parameters=vad_parameters,
                language=lang_code
            )

            all_words = []
            for seg in segments:
                if seg.words:
                    for w in seg.words:
                        cleaned = w.word.strip()
                        if cleaned and w.start is not None and w.end is not None:
                            all_words.append({
                                "word": cleaned,
                                "start": w.start,
                                "end": w.end
                            })

            if not all_words:
                self.after(0, self._on_transcription_complete, [], "No audible speech detected.")
                return

            self._update_status("Segmenting by natural pauses...")

            # 1. Group words by pause & punctuation
            raw_segments = []
            curr_words = []
            curr_word_objs = []
            curr_start = all_words[0]["start"]
            punctuation_marks = (",", ".", "!", "?", ";", ":", "-", "—")

            for i, w in enumerate(all_words):
                curr_words.append(w["word"])
                curr_word_objs.append(w)
                is_last = (i == len(all_words) - 1)

                if is_last:
                    raw_segments.append({
                        "start": curr_start,
                        "end": w["end"],
                        "text": " ".join(curr_words),
                        "words": list(curr_word_objs)
                    })
                    break

                next_w = all_words[i + 1]
                gap = max(0.0, next_w["start"] - w["end"])
                ends_with_punct = any(w["word"].endswith(p) for p in punctuation_marks)

                should_split = False
                if ends_with_punct and gap >= punct_pause_sec:
                    should_split = True
                elif gap >= min_pause_sec:
                    should_split = True

                if should_split:
                    raw_segments.append({
                        "start": curr_start,
                        "end": w["end"],
                        "text": " ".join(curr_words),
                        "words": list(curr_word_objs)
                    })
                    curr_words = []
                    curr_word_objs = []
                    curr_start = next_w["start"]

            # 2. Build continuous timeline segments (00:00–00:04, 00:04–00:12, ...)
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

            # 3. Detect Voice Gender (Male / Female) if option is enabled
            overall_gender = None
            if self.detect_gender_var.get():
                self._update_status("Detecting voice gender (Male / Female)...")
                try:
                    continuous_segments, overall_gender = detect_gender_for_segments(
                        self.selected_file_path, continuous_segments
                    )
                    self.last_overall_gender = overall_gender
                except Exception as ge:
                    print(f"Gender detection notice: {ge}")
                    self.last_overall_gender = None
            else:
                self.last_overall_gender = None

            # 1. Custom General Format (separated by new line - no gender tags)
            custom_blocks = [
                f"{seg['start_str']}–{seg['end_str']} | {seg['text']}"
                for seg in continuous_segments
            ]
            custom_content = "\n".join(custom_blocks) + "\n"

            # 2. Continuous Clean SRT Subtitle format
            srt_lines = []
            for idx, seg in enumerate(continuous_segments, 1):
                s_srt = format_timestamp_srt(seg["start_sec"])
                e_srt = format_timestamp_srt(seg["end_sec"])
                srt_lines.append(f"{idx}\n{s_srt} --> {e_srt}\n{seg['text']}\n")
            srt_content = "\n".join(srt_lines)

            # 3. Dedicated Male/Female Gender Timeline format
            gender_blocks = []
            for seg in continuous_segments:
                g = seg.get("gender", "Unknown")
                if g not in ["Male", "Female"]:
                    g = "Unknown"
                gender_blocks.append(f"{seg['start_str']}–{seg['end_str']} | {g}")
            gender_content = "\n".join(gender_blocks) + "\n"

            # Store generated outputs in memory (no auto-export to disk)
            self.generated_custom_text = custom_content
            self.generated_srt_text = srt_content
            self.generated_gender_text = gender_content
            self.last_continuous_segments = continuous_segments

            success_msg = f"Done! {len(continuous_segments)} segments transcribed successfully."
            self.after(0, self._on_transcription_complete, continuous_segments, success_msg)

        except Exception as e:
            self.after(0, self._on_transcription_error, str(e))

    def _update_status(self, text):
        self.after(0, lambda: self.status_label.configure(text=text))

    def _on_transcription_complete(self, pause_segments, message):
        self.is_transcribing = False
        self.progress_bar.stop()
        self.progress_bar.pack_forget()
        self.transcribe_btn.configure(state="normal", text="🚀 Start Transcription")
        self.status_label.configure(text=f"✅ {message}")

        # 1. Render Interactive Sync Segment Cards in Tab 1
        self._render_sync_segment_cards(pause_segments)
        self.tabview.set("🎧 Live Sync Preview")

        # 2. Update textboxes in Tab 2, 3 & 4
        self.custom_textbox.delete("1.0", "end")
        self.custom_textbox.insert("1.0", self.generated_custom_text)

        self.srt_textbox.delete("1.0", "end")
        self.srt_textbox.insert("1.0", self.generated_srt_text)

        self.gender_textbox.delete("1.0", "end")
        self.gender_textbox.insert("1.0", self.generated_gender_text)

        gender_info = ""
        if self.last_overall_gender and self.last_overall_gender.get("gender") in ["Male", "Female"]:
            og = self.last_overall_gender
            icon = "👨" if og["gender"] == "Male" else "👩"
            conf = int(og.get("confidence", 0) * 100)
            pitch = og.get("pitch_hz", 0)
            gender_info = f"\n🗣️ Speaker Gender: {icon} {og['gender']} ({conf}% confidence, {pitch} Hz)"

        msg = (
            f"Transcription Completed Successfully!\n\n"
            f"{len(pause_segments)} continuous pause-based segments generated.{gender_info}\n\n"
            f"💾 Use 'Save TXT', 'Save SRT', or 'Save Gender TXT' below to export your files manually."
        )
        messagebox.showinfo("Success", msg)

    def _on_transcription_error(self, err_msg):
        self.is_transcribing = False
        self.progress_bar.stop()
        self.progress_bar.pack_forget()
        self.transcribe_btn.configure(state="normal", text="🚀 Start Transcription")
        self.status_label.configure(text="❌ Error occurred")
        messagebox.showerror("Transcription Error", f"An error occurred during transcription:\n\n{err_msg}")

    def _open_sync_previewer(self):
        if not self.selected_file_path:
            messagebox.showwarning("No Audio", "Please select or transcribe an audio file first!")
            return

        base_name = os.path.splitext(self.selected_file_path)[0]
        html_path = f"{base_name}_preview.html"

        if not os.path.exists(html_path):
            if self.last_continuous_segments:
                try:
                    generate_interactive_preview(
                        self.selected_file_path,
                        self.last_continuous_segments,
                        html_path,
                        overall_gender=self.last_overall_gender
                    )
                except Exception as e:
                    messagebox.showerror("Preview Error", f"Could not create preview file:\n{e}")
                    return
            else:
                messagebox.showwarning("No Preview", "Please transcribe the audio first before previewing.")
                return

        file_url = f"file:///{os.path.abspath(html_path).replace(os.sep, '/')}"
        webbrowser.open(file_url)

    def _copy_to_clipboard(self):
        active_tab = self.tabview.get()
        if "SRT" in active_tab:
            text_to_copy = self.srt_textbox.get("1.0", "end-1c")
            tab_name = "SRT subtitle"
        elif "Gender" in active_tab:
            text_to_copy = self.gender_textbox.get("1.0", "end-1c")
            tab_name = "Gender timeline"
        else:
            text_to_copy = self.custom_textbox.get("1.0", "end-1c")
            tab_name = "Transcript"

        if text_to_copy.strip():
            self.clipboard_clear()
            self.clipboard_append(text_to_copy)
            messagebox.showinfo("Copied", f"{tab_name} copied to clipboard!")
        else:
            messagebox.showwarning("Empty", "No text to copy!")

    def _save_txt_file(self):
        content = self.custom_textbox.get("1.0", "end-1c")
        if not content.strip():
            messagebox.showwarning("Empty", "No content to save!")
            return
        initial_dir = self.last_saved_dir if self.last_saved_dir else os.getcwd()
        base_name = os.path.splitext(os.path.basename(self.selected_file_path))[0] if self.selected_file_path else "transcript"
        path = filedialog.asksaveasfilename(
            initialdir=initial_dir,
            initialfile=f"{base_name}_pause_transcript.txt",
            defaultextension=".txt",
            filetypes=[("Text file", "*.txt"), ("All Files", "*.*")],
            title="Save General Pause Transcript As"
        )
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
            self.last_saved_dir = os.path.dirname(os.path.abspath(path))
            messagebox.showinfo("Saved", f"General transcript file saved successfully to:\n{path}")

    def _save_srt_file(self):
        content = self.srt_textbox.get("1.0", "end-1c")
        if not content.strip():
            messagebox.showwarning("Empty", "No content to save!")
            return
        initial_dir = self.last_saved_dir if self.last_saved_dir else os.getcwd()
        base_name = os.path.splitext(os.path.basename(self.selected_file_path))[0] if self.selected_file_path else "subtitles"
        path = filedialog.asksaveasfilename(
            initialdir=initial_dir,
            initialfile=f"{base_name}.srt",
            defaultextension=".srt",
            filetypes=[("SubRip Subtitle", "*.srt"), ("All Files", "*.*")],
            title="Save SRT Subtitle As"
        )
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
            self.last_saved_dir = os.path.dirname(os.path.abspath(path))
            messagebox.showinfo("Saved", f"SRT file saved successfully to:\n{path}")

    def _save_gender_txt_file(self):
        content = self.gender_textbox.get("1.0", "end-1c")
        if not content.strip():
            messagebox.showwarning("Empty", "No gender timeline data to save!\nPlease transcribe an audio file with gender detection enabled first.")
            return
        initial_dir = self.last_saved_dir if self.last_saved_dir else os.getcwd()
        base_name = os.path.splitext(os.path.basename(self.selected_file_path))[0] if self.selected_file_path else "gender_timeline"
        path = filedialog.asksaveasfilename(
            initialdir=initial_dir,
            initialfile=f"{base_name}_gender.txt",
            defaultextension=".txt",
            filetypes=[("Text file", "*.txt"), ("All Files", "*.*")],
            title="Save Male/Female Gender Timeline As"
        )
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
            self.last_saved_dir = os.path.dirname(os.path.abspath(path))
            messagebox.showinfo("Saved", f"Gender timeline file saved successfully to:\n{path}")

    def _open_output_folder(self):
        folder = self.last_saved_dir if os.path.exists(self.last_saved_dir) else os.getcwd()
        try:
            if sys.platform == "win32":
                os.startfile(folder)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", folder])
            else:
                subprocess.Popen(["xdg-open", folder])
        except Exception as e:
            messagebox.showwarning("Open Folder", f"Could not automatically open folder:\n{folder}\n\nError: {e}")

    def _on_close(self):
        try:
            pygame.mixer.music.stop()
            pygame.mixer.quit()
        except Exception:
            pass
        self.destroy()


if __name__ == "__main__":
    app = PauseTranscriberApp()
    app.mainloop()
