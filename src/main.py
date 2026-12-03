import os
import json
from analyzer import analyze_reference_style, select_source_segments, download_hq_segments
from music_sync import select_music_from_catalog, analyze_beats
from renderer import build_final_video


def main():
    os.makedirs("work", exist_ok=True)
    os.makedirs("output", exist_ok=True)

    source_url = os.environ["SOURCE_VIDEO_URL"].strip()
    ref_url = os.environ["REFERENCE_VIDEO_URL"].strip()
    extra_prompt = os.environ.get("EXTRA_PROMPT", "").strip()

    print("1/5: Referans video tarzı analiz ediliyor...")
    style = analyze_reference_style(ref_url, extra_prompt)
    print("Çıkarılan Tarz Reçetesi:", json.dumps(style, indent=2, ensure_ascii=False))

    print("2/5: Kaynak videodan en iyi kesitler seçiliyor...")
    segments = select_source_segments(source_url, style, extra_prompt)
    print("Seçilen Kesitler:", json.dumps(segments, indent=2, ensure_ascii=False))

    print("3/5: Seçilen kesitler yüksek kalitede indiriliyor...")
    clip_paths = download_hq_segments(source_url, segments)

    print("4/5: Müzik seçiliyor ve Beat Sync hesaplanıyor...")
    music_path = select_music_from_catalog(style, extra_prompt)
    beat_info = analyze_beats(music_path, style.get("beats_per_cut", 4)) if music_path else None

    print("5/5: Video editleniyor ve render alınıyor...")
    out_file = "output/final_reel.mp4"
    build_final_video(clip_paths, style, music_path, beat_info, out_file)
    print(f"TAMAMLANDI! Çıktı hazır: {out_file}")


if __name__ == "__main__":
    main()
