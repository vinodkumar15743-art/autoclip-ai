import os
import json
import uuid
import textwrap
import subprocess
import urllib.parse
import requests
from gtts import gTTS
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter
import gradio as gr
import imageio_ffmpeg
from google import genai

FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")

def call_gemini(prompt_text, api_key):
    client = genai.Client(api_key=api_key)
    models_to_try = ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-3-flash-preview"]
    last_err = None
    for m_name in models_to_try:
        try:
            response = client.models.generate_content(model=m_name, contents=prompt_text)
            if response and response.text:
                return response.text.strip()
        except Exception as e:
            last_err = e
            continue
    raise last_err

def get_audio_duration(audio_path):
    cmd = [FFMPEG_EXE, "-i", audio_path]
    res = subprocess.run(cmd, stderr=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    for line in res.stderr.splitlines():
        if "Duration:" in line:
            t = line.split("Duration:")[1].split(",")[0].strip()
            h, m, s = t.split(":")
            return float(h)*3600 + float(m)*60 + float(s)
    return 4.0

def fetch_topic_image(keyword, out_path):
    try:
        base_wiki = "https://wikipedia.org"
        search_url = f"{base_wiki}{urllib.parse.quote(keyword)}&gsrnamespace=6&gsrlimit=3&prop=imageinfo&iiprop=url&format=json"
        headers = {"User-Agent": "AutoVideoStudio/1.0"}
        r = requests.get(search_url, headers=headers, timeout=8).json()
        pages = r.get("query", {}).get("pages", {})
        for p in pages.values():
            url = p.get("imageinfo", [{}])[0].get("url", "")
            if url.lower().endswith((".jpg", ".jpeg", ".png")):
                img_bytes = requests.get(url, headers=headers, timeout=10).content
                with open(out_path, "wb") as f:
                    f.write(img_bytes)
                return True
    except:
        pass
    return False

def create_styled_frame(raw_img_path, badge_text, headline, subtext, watermark, theme, w, h, out_img):
    themes = {
        "Royal Blue": ((15, 32, 75), (255, 215, 0), (255, 255, 255)),
        "Clean Light": ((245, 247, 250), (37, 99, 235), (15, 23, 42)),
        "Midnight Tech": ((18, 20, 28), (56, 189, 248), (255, 255, 255)),
        "Emerald Pro": ((12, 48, 38), (52, 211, 153), (255, 255, 255)),
    }
    bg_col, accent_col, text_col = themes.get(theme, themes["Royal Blue"])

    if raw_img_path and os.path.exists(raw_img_path) and theme != "Clean Light":
        try:
            bg = Image.open(raw_img_path).convert("RGB").resize((w, h), Image.Resampling.LANCZOS)
            bg = bg.filter(ImageFilter.GaussianBlur(radius=2))
            bg = ImageEnhance.Brightness(bg).enhance(0.40)
        except:
            bg = Image.new("RGB", (w, h), color=bg_col)
    else:
        bg = Image.new("RGB", (w, h), color=bg_col)

    draw = ImageDraw.Draw(bg)
    pad = 45
    draw.rounded_rectangle([pad, pad, w - pad, h - pad], radius=26, outline=accent_col, width=5)

    try:
        font_badge = ImageFont.load_default(size=30)
        font_head = ImageFont.load_default(size=58 if w < h else 64)
        font_sub = ImageFont.load_default(size=34 if w < h else 38)
    except:
        font_badge = font_head = font_sub = ImageFont.load_default()

    draw.text((pad + 35, pad + 35), badge_text.upper(), fill=accent_col, font=font_badge)

    head_lines = textwrap.wrap(headline.upper(), width=18 if w < h else 32)
    sub_lines = textwrap.wrap(subtext, width=28 if w < h else 48)

    y_pos = int(h * 0.35)
    for line in head_lines:
        draw.text((pad + 35, y_pos), line, fill=text_col, font=font_head)
        y_pos += 72

    y_pos += 25
    sub_col = (71, 85, 105) if theme == "Clean Light" else (210, 215, 225)
    for line in sub_lines:
        draw.text((pad + 35, y_pos), line, fill=sub_col, font=font_sub)
        y_pos += 46

    wm_text = watermark.strip() if watermark.strip() else "AUTO VIDEO STUDIO"
    draw.text((pad + 35, h - pad - 55), wm_text.upper(), fill=accent_col, font=font_badge)
    bg.save(out_img)

def generate_script_preview(prompt, language, scene_count, api_key_input):
    api_key = api_key_input.strip() if api_key_input.strip() else GEMINI_API_KEY
    if not api_key:
        return "", "❌ Gemini API Key missing!"
    if not prompt.strip():
        return "", "❌ Pehle video ka topic likhein!"

    try:
        lang_instruction = "Hindi (Devanagari script)" if "Hindi" in language else "English"
        num_scenes = int(scene_count)
        sys_prompt = f"""
        Create a {num_scenes}-scene viral YouTube video script on: '{prompt}'.
        Return ONLY a valid JSON array of {num_scenes} objects. Each object must have:
        - "badge": short tag like "01 / HOOK", "02 / TIP 1", "03 / TIP 2"
        - "headline": punchy 3-5 word English title for screen
        - "subtext": short 6-10 word English/Hinglish subtitle
        - "narration": spoken voiceover in {lang_instruction} (12-16 words)
        - "search_keyword": 2-word English noun for background photo
        """
        raw_text = call_gemini(sys_prompt, api_key)
        if "```json" in raw_text:
            raw_text = raw_text.split("```json")[1].split("```")[0].strip()
        elif "```" in raw_text:
            raw_text = raw_text.split("```")[1].split("```")[0].strip()
        parsed = json.loads(raw_text)
        return json.dumps(parsed, indent=2, ensure_ascii=False), "✅ Script taiyar hai! Ab 'Step 2: Create Final Video' dabayein."
    except Exception as e:
        return "", f"❌ Error: {str(e)}"

def render_video_from_script(script_json, language, video_format, theme, watermark, voice_speed):
    if not script_json.strip():
        return None, "❌ Pehle 'Step 1: Generate & Preview Script' dabayein!"

    job_id = str(uuid.uuid4())[:6]
    work_dir = f"/tmp/pro_{job_id}"
    os.makedirs(work_dir, exist_ok=True)

    try:
        scenes = json.loads(script_json)
        lang_code = "hi" if "Hindi" in language else "en"
        w, h = (720, 1280) if "9:16" in video_format else (1280, 720)
        scene_videos = []

        for idx, sc in enumerate(scenes):
            audio_path = os.path.join(work_dir, f"aud_{idx}.mp3")
            tts = gTTS(text=sc["narration"], lang=lang_code, slow=(voice_speed == "Slow"))
            tts.save(audio_path)

            final_audio = audio_path
            if voice_speed == "Fast (1.2x)":
                final_audio = os.path.join(work_dir, f"aud_fast_{idx}.mp3")
                subprocess.run([FFMPEG_EXE, "-y", "-i", audio_path, "-filter:a", "atempo=1.2", final_audio], check=True)

            dur = get_audio_duration(final_audio) + 0.35

            raw_img = os.path.join(work_dir, f"raw_{idx}.jpg")
            has_img = fetch_topic_image(sc.get("search_keyword", "technology"), raw_img)

            frame_img = os.path.join(work_dir, f"frame_{idx}.jpg")
            create_styled_frame(
                raw_img if has_img else None,
                sc.get("badge", f"0{idx+1} / SCENE"),
                sc.get("headline", "KEY POINT"),
                sc.get("subtext", ""),
                watermark, theme, w, h, frame_img
            )

            clip_path = os.path.join(work_dir, f"clip_{idx}.mp4")
            frames = int(dur * 24)
            zoom_filter = f"zoompan=z='min(zoom+0.0012,1.10)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps=24"

            cmd = [
                FFMPEG_EXE, "-y",
                "-loop", "1", "-i", frame_img,
                "-i", final_audio,
                "-vf", zoom_filter,
                "-c:v", "libx264", "-t", str(dur),
                "-pix_fmt", "yuv420p", "-preset", "ultrafast",
                "-c:a", "aac", "-b:a", "128k", "-shortest", clip_path
            ]
            subprocess.run(cmd, check=True)
            scene_videos.append(clip_path)

        list_file = os.path.join(work_dir, "list.txt")
        with open(list_file, "w") as f:
            for sv in scene_videos:
                f.write(f"file '{sv}'\n")

        final_out = f"/tmp/final_pro_{job_id}.mp4"
        subprocess.run([FFMPEG_EXE, "-y", "-f", "concat", "-safe", "0", "-i", list_file, "-c", "copy", final_out], check=True)
        return final_out, "✅ Final Video taiyar hai! Download karein."
    except Exception as e:
        return None, f"❌ Error: {str(e)}"

def merge_uploaded_videos(v1, v2, v3, clip_sec, video_format):
    files = [v for v in [v1, v2, v3] if v is not None]
    if not files:
        return None, "❌ Kam se kam ek video upload karein!"
    job_id = str(uuid.uuid4())[:6]
    work_dir = f"/tmp/clip_{job_id}"
    os.makedirs(work_dir, exist_ok=True)
    try:
        clips = []
        vf = "scale=-2:480,crop=270:480" if "9:16" in video_format else "scale=-2:480"
        for i, vp in enumerate(files):
            out_c = os.path.join(work_dir, f"c_{i}.mp4")
            subprocess.run([
                FFMPEG_EXE, "-y", "-i", vp, "-t", str(int(clip_sec)),
                "-vf", vf, "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28",
                "-c:a", "aac", "-b:a", "96k", out_c
            ], check=True)
            clips.append(out_c)
        list_f = os.path.join(work_dir, "list.txt")
        with open(list_f, "w") as f:
            for c in clips:
                f.write(f"file '{c}'\n")
        merged = f"/tmp/merged_{job_id}.mp4"
        subprocess.run([FFMPEG_EXE, "-y", "-f", "concat", "-safe", "0", "-i", list_f, "-c", "copy", merged], check=True)
        return merged, "✅ Videos successfully clipped & merged!"
    except Exception as e:
        return None, f"❌ Error: {str(e)}"

def generate_seo(topic, api_key_input):
    api_key = api_key_input.strip() if api_key_input.strip() else GEMINI_API_KEY
