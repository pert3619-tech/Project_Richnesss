import os
import subprocess


def run_ffmpeg(args):
    cmd = ["ffmpeg", "-y"] + args
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg hatası:\n{res.stderr}")


def get_duration(path: str) -> float:
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", path],
        capture_output=True, text=True
    )
    return float(res.stdout.strip())


def has_audio_stream(path: str) -> bool:
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_type", "-of", "csv=p=0", path],
        capture_output=True, text=True
    )
    return bool(res.stdout.strip())


def build_final_video(clip_paths: list, style: dict, music_path: str | None, beat_info: dict | None, output_path: str):
    intervals = beat_info["cut_intervals"] if beat_info else [2.5] * 30
    target_total = style.get("target_duration_sec", 30)

    subclips = []
    interval_idx = 0
    total_dur = 0.0

    color_map = {
        "high_contrast": "eq=contrast=1.15:saturation=1.2:brightness=-0.02",
        "dark_moody": "eq=contrast=1.2:saturation=0.75:brightness=-0.07",
        "vibrant": "eq=contrast=1.08:saturation=1.35",
        "natural": "null"
    }
    color_vf = color_map.get(style.get("color_grade", "natural"), "null")
    beat_effect = style.get("beat_effect", "none")

    for clip in clip_paths:
        clip_dur = get_duration(clip)
        clip_has_audio = has_audio_stream(clip)
        cursor = 0.0

        while cursor + 0.6 < clip_dur and total_dur < target_total:
            step = intervals[interval_idx % len(intervals)]
            interval_idx += 1
            dur = min(step, clip_dur - cursor)
            if dur < 0.6:
                break

            sub_out = f"work/sub_{len(subclips):03d}.mp4"

            vf_chain = [
                "scale=1080:1920:force_original_aspect_ratio=increase",
                "crop=1080:1920",
                "fps=30",
                "setsar=1"
            ]
            if color_vf != "null":
                vf_chain.append(color_vf)

            if beat_effect == "flash":
                vf_chain.append("fade=t=in:st=0:d=0.10:color=white")
            elif beat_effect == "zoom_pulse":
                vf_chain.append("crop=w='if(lt(t,0.2),iw*0.92,iw)':h='if(lt(t,0.2),ih*0.92,ih)',scale=1080:1920")

            vf_chain.append("format=yuv420p")

            ff_args = ["-ss", str(cursor), "-t", str(dur), "-i", clip]
            if not clip_has_audio:
                ff_args.extend(["-f", "lavfi", "-t", str(dur), "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"])

            ff_args.extend([
                "-vf", ",".join(vf_chain),
                "-c:v", "libx264", "-preset", "fast", "-crf", "20",
                "-c:a", "aac", "-ar", "44100", "-ac", "2",
                "-shortest", sub_out
            ])
            run_ffmpeg(ff_args)

            subclips.append(sub_out)
            cursor += dur
            total_dur += dur

    if not subclips:
        raise RuntimeError("Hiç geçerli alt klip oluşturulamadı.")

    concat_file = "work/concat.txt"
    with open(concat_file, "w") as f:
        for sc in subclips:
            f.write(f"file '{os.path.abspath(sc)}'\n")

    merged_video = "work/merged_no_sub.mp4"
    run_ffmpeg(["-f", "concat", "-safe", "0", "-i", concat_file, "-c", "copy", merged_video])

    ass_path = "work/subs.ass"
    has_subs = False
    if style.get("use_subtitles", True) or style.get("hook_text"):
        from subtitle_gen import generate_ass_subtitles
        has_subs = generate_ass_subtitles(
            merged_video,
            ass_path,
            style.get("subtitle_style", "bold_yellow_highlight"),
            style.get("hook_text", "")
        )

    video_vf = f"ass={ass_path}" if has_subs else "null"

    if music_path:
        if style.get("music_focus") == "music_dominant":
            orig_vol, mus_vol = "0.35", "0.85"
        else:
            orig_vol, mus_vol = "1.0", "0.18"

        filter_complex = (
            f"[0:a]volume={orig_vol}[a0];"
            f"[1:a]volume={mus_vol},afade=t=out:st={max(0, total_dur-1.5)}:d=1.5[a1];"
            f"[a0][a1]amix=inputs=2:duration=first:dropout_transition=2[aout]"
        )

        args = ["-i", merged_video, "-stream_loop", "-1", "-i", music_path]
        if has_subs:
            filter_complex = f"[0:v]{video_vf}[vout];" + filter_complex
            args.extend(["-filter_complex", filter_complex, "-map", "[vout]", "-map", "[aout]"])
        else:
            args.extend(["-filter_complex", filter_complex, "-map", "0:v", "-map", "[aout]"])

        args.extend(["-c:v", "libx264", "-preset", "fast", "-crf", "19", "-c:a", "aac", "-b:a", "192k", "-shortest", output_path])
        run_ffmpeg(args)
    else:
        if has_subs:
            run_ffmpeg(["-i", merged_video, "-vf", video_vf, "-c:v", "libx264", "-preset", "fast", "-crf", "19", "-c:a", "copy", output_path])
        else:
            os.replace(merged_video, output_path)
