import subprocess
from faster_whisper import WhisperModel


def format_ass_time(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    if cs >= 100:
        cs = 99
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def generate_ass_subtitles(video_path: str, output_ass: str, style_name: str, hook_text: str = "") -> bool:
    audio_tmp = "work/sub_audio.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-i", video_path, "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1", audio_tmp],
        capture_output=True
    )

    model = WhisperModel("base", device="cpu", compute_type="int8")
    segments, _ = model.transcribe(audio_tmp, word_timestamps=True)

    words = []
    for seg in segments:
        if seg.words:
            for w in seg.words:
                words.append({"word": w.word.strip(), "start": w.start, "end": w.end})

    if not words and not hook_text:
        return False

    primary_color = "&H00FFFFFF"
    highlight_color = "&H0000FFFF" if style_name == "bold_yellow_highlight" else "&H0000FFAA"

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,74,{primary_color},&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,6,2,2,60,60,340,1
Style: Hook,DejaVu Sans,68,&H0000FFFF,&H000000FF,&H00000000,&HB0000000,-1,0,0,0,100,100,0,0,3,12,0,8,80,80,220,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []

    if hook_text:
        safe_hook = hook_text.replace("{", "").replace("}", "")
        events.append(f"Dialogue: 1,0:00:00.00,0:00:03.20,Hook,,0,0,0,,{safe_hook}")

    chunk_size = 3
    for i in range(0, len(words), chunk_size):
        chunk = words[i:i + chunk_size]
        for active_idx, active_w in enumerate(chunk):
            st = format_ass_time(active_w["start"])
            en = format_ass_time(active_w["end"])
            line_parts = []
            for j, w in enumerate(chunk):
                txt = w["word"].upper()
                if j == active_idx:
                    line_parts.append(f"{{\\c{highlight_color}}}{txt}{{\\c{primary_color}}}")
                else:
                    line_parts.append(txt)
            events.append(f"Dialogue: 0,{st},{en},Default,,0,0,0,,{' '.join(line_parts)}")

    with open(output_ass, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(events))

    return True
