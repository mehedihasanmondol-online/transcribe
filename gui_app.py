import os
import sys
import threading
import platform
import subprocess
import webbrowser
from datetime import timedelta
import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk

try:
    import windnd
    HAS_WINDND = True
except (ImportError, Exception):
    windnd = None
    HAS_WINDND = False

from faster_whisper import WhisperModel
from preview_generator import generate_interactive_preview

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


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

        self.title("Voiceover Natural Pause Transcriber")
        self.geometry("1020x760")
        self.minsize(880, 660)

        self.selected_file_path = ""
        self.is_transcribing = False
        self.generated_custom_text = ""
        self.generated_srt_text = ""
        self.last_continuous_segments = []
        self.last_saved_dir = os.path.dirname(os.path.abspath(__file__))

        self._build_ui()
        self._setup_drag_and_drop()

    def _build_ui(self):
        # Header
        header_frame = ctk.CTkFrame(self, fg_color="transparent")
        header_frame.pack(fill="x", padx=20, pady=(15, 10))

        title_label = ctk.CTkLabel(
            header_frame,
            text="🎙️ Natural Pause Transcriber",
            font=ctk.CTkFont(size=22, weight="bold")
        )
        title_label.pack(side="left")

        subtitle_label = ctk.CTkLabel(
            header_frame,
            text="Natural Voiceover & Punctuation Break Segmentation",
            font=ctk.CTkFont(size=12),
            text_color="gray70"
        )
        subtitle_label.pack(side="left", padx=15, pady=(5, 0))

        # Main Layout: Left controls / Right preview
        main_container = ctk.CTkFrame(self, fg_color="transparent")
        main_container.pack(fill="both", expand=True, padx=20, pady=5)
        main_container.grid_columnconfigure(0, weight=4)
        main_container.grid_columnconfigure(1, weight=6)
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
        self.device_combo.pack(fill="x", padx=10, pady=(0, 20))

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

        # ================= RIGHT PANEL (OUTPUT PREVIEW) =================
        right_panel = ctk.CTkFrame(main_container)
        right_panel.grid(row=0, column=1, sticky="nsew", padx=(10, 0), pady=0)

        # Tabview for Custom Format vs SRT
        self.tabview = ctk.CTkTabview(right_panel)
        self.tabview.pack(fill="both", expand=True, padx=10, pady=(5, 10))

        tab_custom = self.tabview.add("Custom Pause Format")
        tab_srt = self.tabview.add("SRT Subtitle")

        # Custom Format Textbox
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

        # SRT Textbox
        self.srt_textbox = ctk.CTkTextbox(tab_srt, font=ctk.CTkFont(family="Consolas", size=13), wrap="none")
        self.srt_textbox.pack(fill="both", expand=True, padx=5, pady=5)
        self.srt_textbox.insert("1.0", "SRT subtitle content will appear here...")

        # Action Buttons below preview
        btn_bar = ctk.CTkFrame(right_panel, fg_color="transparent")
        btn_bar.pack(fill="x", padx=10, pady=(0, 10))

        preview_btn = ctk.CTkButton(
            btn_bar,
            text="🔍 Sync Previewer",
            command=self._open_sync_previewer,
            width=140,
            height=34,
            fg_color="#0D9488",
            hover_color="#0F766E",
            font=ctk.CTkFont(weight="bold")
        )
        preview_btn.pack(side="left", padx=(0, 6))

        copy_btn = ctk.CTkButton(
            btn_bar,
            text="📋 Copy Text",
            command=self._copy_to_clipboard,
            width=110,
            height=34
        )
        copy_btn.pack(side="left", padx=4)

        save_txt_btn = ctk.CTkButton(
            btn_bar,
            text="💾 Save TXT",
            command=self._save_txt_file,
            width=100,
            height=34
        )
        save_txt_btn.pack(side="left", padx=4)

        save_srt_btn = ctk.CTkButton(
            btn_bar,
            text="💾 Save SRT",
            command=self._save_srt_file,
            width=100,
            height=34
        )
        save_srt_btn.pack(side="left", padx=4)

        open_folder_btn = ctk.CTkButton(
            btn_bar,
            text="📁 Open Folder",
            command=self._open_output_folder,
            width=110,
            height=34,
            fg_color="gray30",
            hover_color="gray40"
        )
        open_folder_btn.pack(side="right", padx=(6, 0))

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
        else:
            messagebox.showerror("File Error", f"Cannot find file:\n{file_path}")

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

        self.is_transcribing = True
        self.transcribe_btn.configure(state="disabled", text="⏳ Transcribing...")
        self.progress_bar.pack(fill="x", padx=10, pady=(0, 5))
        self.progress_bar.start()
        self.status_label.configure(text="Loading Whisper model...")

        thread = threading.Thread(target=self._run_transcription_worker, daemon=True)
        thread.start()

    def _run_transcription_worker(self):
        try:
            # Read parameters from UI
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

            # Save automatically next to audio file
            base_name = os.path.splitext(self.selected_file_path)[0]
            txt_path = f"{base_name}_pause_transcript.txt"
            srt_path = f"{base_name}.srt"
            html_path = f"{base_name}_preview.html"

            # Custom format (separated by new line):
            # 00:00–00:04 | [transcribe text]
            # 00:04–00:12 | [transcribe text]
            custom_blocks = [
                f"{seg['start_str']}–{seg['end_str']} | {seg['text']}"
                for seg in continuous_segments
            ]
            custom_content = "\n".join(custom_blocks) + "\n"

            # Continuous SRT Subtitle format
            srt_lines = []
            for idx, seg in enumerate(continuous_segments, 1):
                s_srt = format_timestamp_srt(seg["start_sec"])
                e_srt = format_timestamp_srt(seg["end_sec"])
                srt_lines.append(f"{idx}\n{s_srt} --> {e_srt}\n{seg['text']}\n")
            srt_content = "\n".join(srt_lines)

            with open(txt_path, "w", encoding="utf-8") as f:
                f.write(custom_content)

            with open(srt_path, "w", encoding="utf-8") as f:
                f.write(srt_content)

            # Generate Interactive Synchronized Previewer
            try:
                generate_interactive_preview(self.selected_file_path, continuous_segments, html_path)
            except Exception as e:
                print(f"Notice: Preview generation failed: {e}")

            self.generated_custom_text = custom_content
            self.generated_srt_text = srt_content
            self.last_continuous_segments = continuous_segments

            success_msg = f"Done! {len(continuous_segments)} segments generated.\nSaved to: {os.path.basename(txt_path)}"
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

        # Update textboxes
        self.custom_textbox.delete("1.0", "end")
        self.custom_textbox.insert("1.0", self.generated_custom_text)

        self.srt_textbox.delete("1.0", "end")
        self.srt_textbox.insert("1.0", self.generated_srt_text)

        msg = (
            f"Transcription Completed Successfully!\n\n"
            f"{len(pause_segments)} continuous pause-based segments generated.\n\n"
            f"💡 Click '🔍 Sync Previewer' to check word-by-word playback in your browser!"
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
                    generate_interactive_preview(self.selected_file_path, self.last_continuous_segments, html_path)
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
        text_to_copy = self.custom_textbox.get("1.0", "end-1c") if "Pause" in active_tab else self.srt_textbox.get("1.0", "end-1c")
        if text_to_copy.strip():
            self.clipboard_clear()
            self.clipboard_append(text_to_copy)
            messagebox.showinfo("Copied", f"{active_tab} content copied to clipboard!")
        else:
            messagebox.showwarning("Empty", "No text to copy!")

    def _save_txt_file(self):
        content = self.custom_textbox.get("1.0", "end-1c")
        if not content.strip():
            messagebox.showwarning("Empty", "No content to save!")
            return
        initial_dir = self.last_saved_dir if self.last_saved_dir else os.getcwd()
        path = filedialog.asksaveasfilename(
            initialdir=initial_dir,
            defaultextension=".txt",
            filetypes=[("Text file", "*.txt")],
            title="Save Pause Transcript As"
        )
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
            messagebox.showinfo("Saved", f"File saved successfully to:\n{path}")

    def _save_srt_file(self):
        content = self.srt_textbox.get("1.0", "end-1c")
        if not content.strip():
            messagebox.showwarning("Empty", "No content to save!")
            return
        initial_dir = self.last_saved_dir if self.last_saved_dir else os.getcwd()
        path = filedialog.asksaveasfilename(
            initialdir=initial_dir,
            defaultextension=".srt",
            filetypes=[("SubRip Subtitle", "*.srt")],
            title="Save SRT Subtitle As"
        )
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
            messagebox.showinfo("Saved", f"File saved successfully to:\n{path}")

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


if __name__ == "__main__":
    app = PauseTranscriberApp()
    app.mainloop()
