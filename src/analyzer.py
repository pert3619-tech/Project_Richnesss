import json
import os
import subprocess
import time
from google import genai
from google.genai import types


def get_client():
    return genai.Client(api_key=os.environ["GEMINI_API_KEY"])


def run_cmd(cmd):
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Komut hatası: {' '.join(cmd)}\n{res.stderr}")
    return res.stdout


def get_ytdlp_base_args():
    args = ["yt-dlp", "--no-playlist", "--js-runtimes", "node"]
    if os.path.exists("cookies.txt"):
        args.extend(["--cookies", "cookies.txt"])
    return args


def get_video_duration(url: str) -> float:
    cmd = get_ytdlp_base_args() + ["--dump-json", url]
    out = run_cmd(cmd)
    info = json.loads(out)
    return float(info.get("duration", 0))


def upload_and_wait(client, file_path: str):
    print(f"Gemini'ye yükleniyor: {file_path}")
    uploaded = client.files.upload(file=file_path)
    while uploaded.state.name == "PROCESSING":
        time.sleep(4)
        uploaded = client.files.get(name=uploaded.name)
    if uploaded.state.name == "FAILED":
        raise RuntimeError(f"Gemini dosya işleme hatası: {file_path}")
    return uploaded


def analyze_reference_style(ref_url: str, extra_prompt: str) -> dict:
    client = get_client()
    ref_path = "work/ref_video.mp4"

    cmd = get_ytdlp_base_args() + [
        "-f", "bv*[height<=720][ext=mp4]+ba[ext=m4a]/b[height<=720][ext=mp4]/b",
        "--merge-output-format", "mp4",
        "-o", ref_path,
        ref_url
    ]
    run_cmd(cmd)

    ref_file = upload_and_wait(client, ref_path)

    prompt = f"""
    Sen uzman bir kısa video (TikTok, Reels, YT Shorts) editörüsün.
    Bu referans videoyu dikkatlice izle ve teknik edit tarzını analiz et.
    Kullanıcının ek talimatı: "{extra_prompt}"

    Aşağıdaki JSON şemasına birebir uyan bir çıktı üret:
    {{
      "pacing": "fast" | "medium" | "slow",
      "beats_per_cut": 2 | 4 | 8,
      "target_duration_sec": 15 ile 55 arası tam sayı,
      "use_subtitles": true veya false,
      "subtitle_style": "bold_yellow_highlight" | "clean_white" | "minimal",
      "use_music": true veya false,
      "music_focus": "background_low" | "music_dominant",
      "desired_mood": "müzik için İngilizce ruh hali ve tür anahtar kelimeleri",
      "color_grade": "high_contrast" | "dark_moody" | "vibrant" | "natural",
      "beat_effect": "zoom_pulse" | "flash" | "none",
      "hook_text": "Videonun ilk 3 saniyesinde üstte görünecek dikkat çekici kısa başlık (referansta yoksa boş string '')",
      "style_summary": "Bu tarzın kısa özeti"
    }}
    """

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=[ref_file, prompt],
        config=types.GenerateContentConfig(response_mime_type="application/json")
    )

    client.files.delete(name=ref_file.name)
    return json.loads(response.text)


def select_source_segments(source_url: str, style: dict, extra_prompt: str) -> list:
    client = get_client()
    duration = get_video_duration(source_url)
    print(f"Kaynak video süresi: {duration:.1f} saniye")

    if duration > 600:
        media_path = "work/source_audio.mp3"
        cmd = get_ytdlp_base_args() + [
            "-x", "--audio-format", "mp3", "--audio-quality", "5",
            "-o", media_path,
            source_url
        ]
    else:
        media_path = "work/source_preview.mp4"
        cmd = get_ytdlp_base_args() + [
            "-f", "bv*[height<=480][ext=mp4]+ba[ext=m4a]/b[height<=480]/b",
            "--merge-output-format", "mp4",
            "-o", media_path,
            source_url
        ]

    run_cmd(cmd)
    source_file = upload_and_wait(client, media_path)

    target_sec = style.get("target_duration_sec", 30)
    prompt = f"""
    Bu kaynak videodan/sesten viral bir kısa video (Content Rewards / TikTok / Reels) çıkaracağız.
    Hedeflediğimiz tarz özeti: {style.get('style_summary')}
    Kullanıcının ek talimatı: "{extra_prompt}"
    Toplam video süresi yaklaşık {target_sec} saniye olmalı.

    Kaynak içerikteki en dikkat çekici, duygusal, komik veya aksiyon dolu anları seç.
    İlk segment mutlaka güçlü bir "hook" (izleyiciyi tutacak giriş) olsun.
    Her segment en az 2 saniye, en fazla 15 saniye olsun ve toplamları ~{target_sec} saniye civarı etsin.

    Sadece şu JSON formatında yanıt ver:
    {{
      "segments": [
        {{"start": "HH:MM:SS", "end": "HH:MM:SS", "reason": "kısa sebep"}}
      ]
    }}
    """

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=[source_file, prompt],
        config=types.GenerateContentConfig(response_mime_type="application/json")
    )

    client.files.delete(name=source_file.name)
    if os.path.exists(media_path):
        os.remove(media_path)

    data = json.loads(response.text)
    return data["segments"]


def download_hq_segments(source_url: str, segments: list) -> list:
    clip_paths = []
    for idx, seg in enumerate(segments):
        out_path = f"work/raw_seg_{idx}.mp4"
        section = f"*{seg['start']}-{seg['end']}"
        cmd = get_ytdlp_base_args() + [
            "--download-sections", section,
            "--force-keyframes-at-cuts",
            "-f", "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b",
            "--merge-output-format", "mp4",
            "-o", out_path,
            source_url
        ]
        print(f"Yüksek kalite kesit indiriliyor ({section})...")
        run_cmd(cmd)
        clip_paths.append(out_path)
    return clip_paths
