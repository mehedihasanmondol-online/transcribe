"""
Interactive HTML5 Word-by-Word Synchronized Previewer Generator
Generates a standalone, responsive, modern dark-themed HTML preview
where audio plays in real-time with word-by-word karaoke-style highlighting.
"""

import os
import json
import html

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Transcript Sync Previewer - {title}</title>
  <style>
    :root {{
      --bg: #0f172a;
      --card-bg: #1e293b;
      --card-border: #334155;
      --active-card: #1e3a8a;
      --active-border: #3b82f6;
      --text-main: #f1f5f9;
      --text-muted: #94a3b8;
      --word-hover: #38bdf8;
      --word-active-bg: #eab308;
      --word-active-text: #000000;
      --accent: #2563eb;
      --accent-hover: #1d4ed8;
    }}

    * {{
      box-sizing: border-box;
      margin: 0;
      padding: 0;
    }}

    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      background-color: var(--bg);
      color: var(--text-main);
      padding: 24px;
      line-height: 1.6;
    }}

    .container {{
      max-width: 960px;
      margin: 0 auto;
    }}

    header {{
      background: var(--card-bg);
      border: 1px solid var(--card-border);
      border-radius: 12px;
      padding: 20px 24px;
      margin-bottom: 20px;
      position: sticky;
      top: 16px;
      z-index: 100;
      box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.4);
      backdrop-filter: blur(8px);
    }}

    .header-top {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 14px;
      flex-wrap: wrap;
      gap: 10px;
    }}

    h1 {{
      font-size: 1.25rem;
      font-weight: 700;
      display: flex;
      align-items: center;
      gap: 8px;
    }}

    .badge-info {{
      font-size: 0.8rem;
      background: #334155;
      color: var(--text-muted);
      padding: 4px 10px;
      border-radius: 9999px;
    }}

    .player-row {{
      display: flex;
      align-items: center;
      gap: 16px;
      flex-wrap: wrap;
    }}

    audio {{
      flex: 1;
      min-width: 280px;
      height: 42px;
      border-radius: 8px;
      outline: none;
    }}

    .speed-controls {{
      display: flex;
      gap: 6px;
      align-items: center;
    }}

    .speed-btn {{
      background: #334155;
      color: var(--text-main);
      border: 1px solid #475569;
      padding: 6px 12px;
      border-radius: 6px;
      cursor: pointer;
      font-size: 0.82rem;
      font-weight: 600;
      transition: all 0.15s ease;
    }}

    .speed-btn:hover, .speed-btn.active {{
      background: var(--accent);
      border-color: var(--accent);
      color: white;
    }}

    .btn-copy {{
      background: #10b981;
      color: white;
      border: none;
      padding: 7px 14px;
      border-radius: 6px;
      cursor: pointer;
      font-size: 0.85rem;
      font-weight: 600;
      transition: background 0.15s;
    }}

    .btn-copy:hover {{
      background: #059669;
    }}

    .stats-bar {{
      margin-top: 10px;
      font-size: 0.85rem;
      color: var(--text-muted);
      display: flex;
      gap: 20px;
    }}

    .segment-list {{
      display: flex;
      flex-direction: column;
      gap: 12px;
    }}

    .segment-card {{
      background: var(--card-bg);
      border: 1px solid var(--card-border);
      border-radius: 10px;
      padding: 14px 18px;
      display: flex;
      align-items: flex-start;
      gap: 16px;
      transition: all 0.2s ease;
      cursor: pointer;
    }}

    .segment-card:hover {{
      border-color: #475569;
      transform: translateY(-1px);
    }}

    .segment-card.active-segment {{
      background: #172554;
      border-color: var(--active-border);
      box-shadow: 0 4px 15px rgba(59, 130, 246, 0.25);
    }}

    .time-badge {{
      background: #0f172a;
      border: 1px solid #334155;
      color: #38bdf8;
      padding: 6px 12px;
      border-radius: 8px;
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      font-size: 0.85rem;
      font-weight: 700;
      white-space: nowrap;
      cursor: pointer;
      user-select: none;
      transition: all 0.15s;
      display: flex;
      align-items: center;
      gap: 6px;
    }}

    .time-badge:hover {{
      background: var(--accent);
      color: white;
      border-color: var(--accent);
    }}

    .gender-badge {{
      display: inline-flex;
      align-items: center;
      gap: 5px;
      padding: 4px 10px;
      border-radius: 6px;
      font-size: 0.78rem;
      font-weight: 700;
      letter-spacing: 0.3px;
      white-space: nowrap;
      user-select: none;
    }}
    .gender-badge.male {{
      background: rgba(37, 99, 235, 0.22);
      border: 1px solid #3b82f6;
      color: #93c5fd;
    }}
    .gender-badge.female {{
      background: rgba(219, 39, 119, 0.22);
      border: 1px solid #ec4899;
      color: #fbcfe8;
    }}
    .gender-badge.unknown {{
      background: rgba(100, 116, 139, 0.2);
      border: 1px solid #64748b;
      color: #cbd5e1;
    }}

    .text-content {{
      flex: 1;
      font-size: 1.05rem;
      line-height: 1.7;
    }}

    .word {{
      display: inline-block;
      padding: 1px 4px;
      margin: 1px 2px;
      border-radius: 4px;
      cursor: pointer;
      transition: all 0.1s ease;
      position: relative;
    }}

    .word:hover {{
      background: rgba(56, 189, 248, 0.2);
      color: var(--word-hover);
    }}

    .word.active-word {{
      background-color: var(--word-active-bg);
      color: var(--word-active-text);
      font-weight: bold;
      transform: scale(1.08);
      box-shadow: 0 0 10px rgba(234, 179, 8, 0.6);
      z-index: 10;
    }}

    .tooltip {{
      position: absolute;
      bottom: 125%;
      left: 50%;
      transform: translateX(-50%);
      background: #020617;
      color: #94a3b8;
      padding: 3px 8px;
      font-size: 0.72rem;
      border-radius: 4px;
      white-space: nowrap;
      pointer-events: none;
      opacity: 0;
      transition: opacity 0.15s;
      border: 1px solid #334155;
      font-family: monospace;
    }}

    .word:hover .tooltip {{
      opacity: 1;
    }}

    .hint-bar {{
      margin-top: 15px;
      font-size: 0.8rem;
      color: var(--text-muted);
      text-align: center;
    }}
  </style>
</head>
<body>

  <div class="container">
    <header>
      <div class="header-top">
        <h1>🎙️ Synchronized Word-by-Word Previewer</h1>
        <span class="badge-info">{filename}</span>
        <button class="btn-copy" onclick="copyAllText()">📋 Copy All Text</button>
      </div>

      <div class="player-row">
        <audio id="audioPlayer" controls src="{audio_src}"></audio>
        <div class="speed-controls">
          <span style="font-size:0.8rem; color:var(--text-muted);">Speed:</span>
          <button class="speed-btn" onclick="setSpeed(0.75, this)">0.75x</button>
          <button class="speed-btn active" onclick="setSpeed(1.0, this)">1.0x</button>
          <button class="speed-btn" onclick="setSpeed(1.25, this)">1.25x</button>
          <button class="speed-btn" onclick="setSpeed(1.5, this)">1.5x</button>
        </div>
      </div>

      <div class="stats-bar">
        <span><b>Segments:</b> {total_segments}</span>
        <span><b>Total Words:</b> {total_words}</span>
        {overall_gender_stat}
        <span>💡 <i>Click any word or timestamp to jump directly to that moment.</i></span>
      </div>
    </header>

    <div class="segment-list" id="segmentList">
      {segment_cards_html}
    </div>

    <div class="hint-bar">
      Pause-based Voiceover Transcription Tool &bull; Word-by-Word Real-Time Verification
    </div>
  </div>

  <script>
    const audio = document.getElementById('audioPlayer');
    const allWords = document.querySelectorAll('.word');
    const allSegments = document.querySelectorAll('.segment-card');

    function seekTo(seconds) {{
      audio.currentTime = seconds;
      if (audio.paused) {{
        audio.play();
      }}
    }}

    function setSpeed(rate, btn) {{
      audio.playbackRate = rate;
      document.querySelectorAll('.speed-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
    }}

    function copyAllText() {{
      const textLines = [];
      allSegments.forEach(card => {{
        const timeText = card.querySelector('.time-badge').innerText.replace('▶', '').trim();
        const contentText = Array.from(card.querySelectorAll('.word')).map(w => w.dataset.text).join(' ');
        textLines.push(`${{timeText}} | ${{contentText}}`);
      }});
      navigator.clipboard.writeText(textLines.join('\\n')).then(() => {{
        alert('All segments copied to clipboard!');
      }}).catch(err => {{
        alert('Copy failed: ' + err);
      }});
    }}

    let currentActiveWord = null;
    let currentActiveSegment = null;

    audio.addEventListener('timeupdate', () => {{
      const t = audio.currentTime;

      // 1. Highlight Word
      let foundWord = null;
      for (let i = 0; i < allWords.length; i++) {{
        const start = parseFloat(allWords[i].dataset.start);
        const end = parseFloat(allWords[i].dataset.end);
        if (t >= start && t <= end) {{
          foundWord = allWords[i];
          break;
        }}
      }}

      if (foundWord !== currentActiveWord) {{
        if (currentActiveWord) currentActiveWord.classList.remove('active-word');
        if (foundWord) {{
          foundWord.classList.add('active-word');
        }}
        currentActiveWord = foundWord;
      }}

      // 2. Highlight Segment Card
      let foundSegment = null;
      for (let i = 0; i < allSegments.length; i++) {{
        const sStart = parseFloat(allSegments[i].dataset.startSec);
        const sEnd = parseFloat(allSegments[i].dataset.endSec);
        if (t >= sStart && t < sEnd) {{
          foundSegment = allSegments[i];
          break;
        }}
      }}

      if (foundSegment !== currentActiveSegment) {{
        if (currentActiveSegment) currentActiveSegment.classList.remove('active-segment');
        if (foundSegment) {{
          foundSegment.classList.add('active-segment');
          // Smooth auto-scroll
          foundSegment.scrollIntoView({{ behavior: 'smooth', block: 'nearest' }});
        }}
        currentActiveSegment = foundSegment;
      }}
    }});
  </script>
</body>
</html>
"""


def generate_interactive_preview(
    audio_path: str,
    continuous_segments: list,
    output_html_path: str = None,
    overall_gender: dict = None
) -> str:
    """
    Generates an HTML preview file that allows interactive audio playback
    with real-time word-by-word highlighting, segment seeking, and speaker gender tags.
    """
    if not output_html_path:
        base_name = os.path.splitext(audio_path)[0]
        output_html_path = f"{base_name}_preview.html"

    # Relative path from HTML file to the audio file
    html_dir = os.path.dirname(os.path.abspath(output_html_path))
    audio_abs = os.path.abspath(audio_path)
    try:
        audio_rel_src = os.path.relpath(audio_abs, html_dir).replace("\\", "/")
    except ValueError:
        audio_rel_src = audio_abs.replace("\\", "/")

    total_words = 0
    segment_cards = []

    for seg_idx, seg in enumerate(continuous_segments):
        start_sec = seg["start_sec"]
        end_sec = seg["end_sec"]
        start_str = seg["start_str"]
        end_str = seg["end_str"]
        words = seg.get("words", [])

        total_words += len(words)

        words_html = []
        for w in words:
            w_text = html.escape(w["word"])
            w_start = w["start"]
            w_end = w["end"]
            duration = w_end - w_start
            tooltip = f"{w_start:.2f}s - {w_end:.2f}s ({duration:.2f}s)"

            word_tag = (
                f'<span class="word" data-start="{w_start:.3f}" data-end="{w_end:.3f}" '
                f'data-text="{w_text}" onclick="seekTo({w_start:.3f})">'
                f'{w_text}<span class="tooltip">{tooltip}</span></span>'
            )
            words_html.append(word_tag)

        # Fallback if no word breakdown
        text_inner = " ".join(words_html) if words_html else html.escape(seg["text"])

        # Gender badge for segment
        gender_badge_html = ""
        gender = seg.get("gender")
        if gender in ["Male", "Female"]:
            icon = "👨" if gender == "Male" else "👩"
            g_class = gender.lower()
            conf = int(seg.get("gender_confidence", 0) * 100)
            pitch = seg.get("pitch_hz", 0)
            gender_badge_html = f'<span class="gender-badge {g_class}">{icon} {gender} <span style="opacity:0.75;font-weight:normal;font-size:0.72rem">({pitch}Hz)</span></span>'

        card_html = f"""
        <div class="segment-card" id="seg-{seg_idx}" data-start-sec="{start_sec}" data-end-sec="{end_sec}">
          <div style="display:flex; flex-direction:column; gap:6px; align-items:flex-start;">
            <button class="time-badge" onclick="seekTo({start_sec})">▶ {start_str}–{end_str}</button>
            {gender_badge_html}
          </div>
          <div class="text-content">
            {text_inner}
          </div>
        </div>
        """
        segment_cards.append(card_html)

    overall_gender_stat = ""
    if overall_gender and overall_gender.get("gender") in ["Male", "Female"]:
        g = overall_gender["gender"]
        icon = "👨" if g == "Male" else "👩"
        g_cls = g.lower()
        conf = int(overall_gender.get("confidence", 0) * 100)
        pitch = overall_gender.get("pitch_hz", 0)
        overall_gender_stat = f'<span><b>Speaker:</b> <span class="gender-badge {g_cls}">{icon} {g} ({conf}% | {pitch}Hz)</span></span>'

    rendered_html = HTML_TEMPLATE.format(
        title=os.path.basename(audio_path),
        filename=os.path.basename(audio_path),
        audio_src=audio_rel_src,
        total_segments=len(continuous_segments),
        total_words=total_words,
        overall_gender_stat=overall_gender_stat,
        segment_cards_html="\n".join(segment_cards)
    )

    with open(output_html_path, "w", encoding="utf-8") as f:
        f.write(rendered_html)

    return output_html_path
