import json
import os
import librosa
from google import genai
from google.genai import types


def select_music_from_catalog(style: dict, extra_prompt: str) -> str | None:
    if not style.get("use_music", True):
        return None

    music_dir = "music"
    exts = (".mp3", ".wav", ".m4a", ".aac", ".ogg")
    files_map = {}

    if os.path.exists(music_dir):
        for root, _, filenames in os.walk(music_dir):
            for fname in filenames:
                if fname.lower().endswith(exts):
                    rel_path = os.path.relpath(os.path.join(root, fname), music_dir)
                    files_map[rel_path] = os.path.join(root, fname)

    if not files_map:
        print("Müzik klasöründe şarkı bulunamadı, müziksiz devam ediliyor.")
        return None

    file_names = list(files_map.keys())
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    prompt = f"""
    Video tarzı ve ruh hali: {style.get('desired_mood')}
    Tarz özeti: {style.get('style_summary')}
    Kullanıcı isteği: {extra_prompt}

    Aşağıdaki şarkı dosya adlarından bu video türüne ve ritmine EN UYGUN olanını seç.
    Şarkı listesi:
    {json.dumps(file_names, ensure_ascii=False)}

    Sadece JSON döndür: {{"selected_file": "dosya_adi"}}
    """

    res = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(response_mime_type="application/json")
    )
    selected_name = json.loads(res.text).get("selected_file")

    if selected_name not in files_map:
        selected_name = file_names[0]

    print(f"Seçilen müzik: {selected_name}")
    return files_map[selected_name]


def analyze_beats(music_path: str, beats_per_cut: int = 4) -> dict:
    y, sr = librosa.load(music_path, sr=22050, duration=90)
    tempo, beat_frames = librosa.beat.beat_track(y=y, sr=sr)
    beat_times = librosa.frames_to_time(beat_frames, sr=sr).tolist()

    cut_intervals = []
    if len(beat_times) > beats_per_cut:
        for i in range(0, len(beat_times) - beats_per_cut, beats_per_cut):
            dur = beat_times[i + beats_per_cut] - beat_times[i]
            if 0.6 <= dur <= 6.0:
                cut_intervals.append(round(dur, 3))

    if not cut_intervals:
        cut_intervals = [2.0] * 20

    bpm_val = float(tempo[0]) if hasattr(tempo, "__len__") else float(tempo)
    print(f"Müzik BPM: {bpm_val:.1f} | Örnek beat kesim aralıkları: {cut_intervals[:6]}")

    return {
        "bpm": bpm_val,
        "beat_times": beat_times,
        "cut_intervals": cut_intervals
    }
