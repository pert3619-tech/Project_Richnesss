import json
import os
import requests
import librosa
from google import genai
from google.genai import types


def select_music_from_catalog(style: dict, extra_prompt: str) -> str | None:
    if not style.get("use_music", True):
        return None

    catalog_path = "music/catalog.json"
    if not os.path.exists(catalog_path):
        print("Katalog bulunamadı, müziksiz devam ediliyor.")
        return None

    with open(catalog_path, "r", encoding="utf-8") as f:
        catalog = json.load(f)

    if not catalog:
        return None

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    prompt = f"""
    Video tarzı ve ruh hali: {style.get('desired_mood')}
    Tarz özeti: {style.get('style_summary')}
    Kullanıcı isteği: {extra_prompt}

    Aşağıdaki müzik kataloğundan bu video için EN UYGUN olan şarkının "id" değerini seç.
    Katalog:
    {json.dumps(catalog, ensure_ascii=False)}

    Sadece JSON döndür: {{"selected_id": "..."}}
    """

    res = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(response_mime_type="application/json")
    )
    selected_id = json.loads(res.text)["selected_id"]

    chosen = next((item for item in catalog if item["id"] == selected_id), catalog[0])
    print(f"Seçilen müzik: {chosen['id']} ({chosen['genre']})")

    if chosen.get("url"):
        dl_path = "work/bg_music.mp3"
        r = requests.get(chosen["url"], timeout=60)
        r.raise_for_status()
        with open(dl_path, "wb") as f:
            f.write(r.content)
        return dl_path

    local_path = os.path.join("music", chosen["file"])
    if os.path.exists(local_path):
        return local_path

    print(f"Uyarı: Müzik dosyası bulunamadı ({local_path})")
    return None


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
