import os
import json
import random
import subprocess
import requests
from moviepy import (
    VideoFileClip,
    AudioFileClip,
    concatenate_videoclips
)

from TTS.api import TTS
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

# =========================
# CONFIG
# =========================

PEXELS_API_KEY = "7VKM7q3MrojxZtNHxvXjOjHGcXN8jGZrmq2HDs1FdW7Mc7b3zCw2ZZs0"
OUTPUT_DIR = "output"
os.makedirs(OUTPUT_DIR, exist_ok=True)

QWEN_MODEL = "qwen2.5:7b"

# =========================
# LLM (Qwen 2.5 Local)
# =========================

def run_qwen(prompt):
    result = subprocess.run(
        ["ollama", "run", QWEN_MODEL, prompt],
        capture_output=True,
        text=True
    )
    return result.stdout.strip()

def generate_content(topic):
    prompt = f"""
You are a professional short-form video script writer.

Topic: {topic}

Write:
1. A 130–150 word script for a 1-minute video.
2. A catchy YouTube Shorts title.
3. A YouTube description with exactly 5 niche hashtags.

Respond ONLY in valid JSON:
{{
  "script": "...",
  "title": "...",
  "description": "..."
}}
"""
    for _ in range(3):
        try:
            response = run_qwen(prompt)
            return json.loads(response)
        except:
            continue
    raise RuntimeError("Qwen failed to return valid JSON")

# =========================
# VOICEOVER (TTS)
# =========================

def generate_voiceover(text, output_path):
    tts = TTS("tts_models/en/vctk/vits")
    tts.tts_to_file(text=text, file_path=output_path)

# =========================
# VIDEO FETCHING (Pexels)
# =========================

def fetch_videos(query, count=3):
    headers = {"Authorization": PEXELS_API_KEY}
    url = f"https://api.pexels.com/videos/search?query={query}&per_page=10"

    r = requests.get(url, headers=headers).json()
    videos = r["videos"]

    selected = random.sample(videos, min(count, len(videos)))
    paths = []

    for i, v in enumerate(selected):
        video_url = v["video_files"][0]["link"]
        path = f"{OUTPUT_DIR}/clip_{i}.mp4"
        with open(path, "wb") as f:
            f.write(requests.get(video_url).content)
        paths.append(path)

    return paths

# =========================
# VIDEO CREATION (9:16)
# =========================

def create_vertical_video(video_paths, audio_path, output_path):
    clips = []

    for path in video_paths:
        clip = VideoFileClip(path)
        clip = clip.resize(height=1920)
        clip = clip.crop(
            x_center=clip.w / 2,
            width=1080
        )
        clips.append(clip)

    final = concatenate_videoclips(clips, method="compose")
    audio = AudioFileClip(audio_path)

    final = final.set_audio(audio).set_duration(audio.duration)

    final.write_videofile(
        output_path,
        fps=30,
        codec="libx264",
        audio_codec="aac",
        threads=4
    )

# =========================
# SUBTITLES (Lower Third)
# =========================

def burn_subtitles(video_path, audio_path, output_path):
    # Requires whisper or whisper-timestamped installed
    subprocess.run([
        "whisper",
        audio_path,
        "--model", "base",
        "--output_format", "srt"
    ])

    srt_file = audio_path.replace(".wav", ".srt")

    subprocess.run([
        "ffmpeg",
        "-y",
        "-i", video_path,
        "-vf",
        "subtitles=%s:force_style='Alignment=2,Fontsize=36,MarginV=80'" % srt_file,
        output_path
    ])

# =========================
# YOUTUBE UPLOAD
# =========================

def upload_to_youtube(video_path, title, description, credentials):
    youtube = build("youtube", "v3", credentials=credentials)

    request = youtube.videos().insert(
        part="snippet,status",
        body={
            "snippet": {
                "title": title,
                "description": description,
                "categoryId": "28"
            },
            "status": {
                "privacyStatus": "public"
            }
        },
        media_body=MediaFileUpload(video_path)
    )
    request.execute()

# =========================
# MAIN PIPELINE
# =========================

def main():
    topic = input("Enter topic: ").strip()

    print("Generating script & metadata...")
    content = generate_content(topic)

    audio_path = f"{OUTPUT_DIR}/voice.wav"
    raw_video = f"{OUTPUT_DIR}/raw.mp4"
    final_video = f"{OUTPUT_DIR}/final.mp4"

    print("Generating voiceover...")
    generate_voiceover(content["script"], audio_path)

    print("Fetching stock videos...")
    videos = fetch_videos(topic)

    print("Creating vertical video...")
    create_vertical_video(videos, audio_path, raw_video)

    print("Burning subtitles...")
    burn_subtitles(raw_video, audio_path, final_video)

    print("READY FOR UPLOAD")
    print("Title:", content["title"])
    print("Description:", content["description"])

    # Uncomment once YouTube OAuth is set up
    # upload_to_youtube(final_video, content["title"], content["description"], CREDS)

if __name__ == "__main__":
    main()
