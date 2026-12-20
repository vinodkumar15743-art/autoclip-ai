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

def generate_voice(text, lang_code, out_audio):
    tts = gTTS(text=text, lang=lang_code, slow=False)
    tts.save(out_audio)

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
        search_url = f"https://wikipedia.org{urllib.parse.quote(keyword)}&gsrnamespace=6&gsrlimit=3&prop=imageinfo&iiprop=url&format=json"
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

def create_cinematic_frame(raw_img_path, badge_text, headline, subtext, w, h, out_img):
    # Base background (Real image with dark cinematic overlay OR deep studio gradient)
    if raw_img_path and os.path.exists(raw_img_path):
        try:
            bg = Image.open(raw_img_path).convert("RGB")
            bg = bg.resize((w, h), Image.Resampling.LANCZOS)
            bg = bg.filter(ImageFilter.GaussianBlur(radius=2))
            bg = ImageEnhance.Brightness(bg).enhance(0.38)
        except:
            bg = Image.new("RGB", (w, h), color=(14, 16, 24))
    else:
        bg = Image.new("RGB", (w, h), color=(14, 16, 24))

    draw = ImageDraw.Draw(bg)

    # Subtle studio frame border
    pad = 45
    draw.rounded_rectangle([pad, pad, w - pad, h - pad], radius=28, outline=(65, 70, 85), width=3)

    # Fonts
    try:
        font_badge = ImageFont.load_default(size=28)
        font_head = ImageFont.load_default(size=58 if w < h else 64)
        font_sub = ImageFont.load_default(size=34 if w < h else 38)
    except:
        font_badge = font_head = font_sub = ImageFont.load_default()

    # Top Badge (e.g. "01 / INSIGHT")
    draw.text((pad + 35, pad + 35), badge_text.upper(), fill=(160, 170, 190), font=font_badge)

    # Center Bold Headline (Higgsfield style uppercase bold look)
    wrap_w = 18 if w < h else 32
    head_lines = textwrap.wrap(headline.upper(), width=wrap_w)
    sub_lines = textwrap.wrap(subtext, width=28 if w < h else 48)

    y_pos = int(h * 0.36)
    for line in head_lines:
        draw.text((pad + 35, y_pos), line, fill=(255, 255, 255), font=font_head)
        y_pos += 72

    y_pos += 25
    for line in sub_lines:
        draw.text((pad + 35, y_pos), line, fill=(185, 190, 205), font=font_sub)
        y_pos += 46

    # Bottom Watermark
    draw.text((pad + 35, h - pad - 55), "AI CREATIVE STUDIO", fill=(110, 115, 130), font=font_badge)
    bg.save(out_img)

def create_pro_video(prompt, language, video_format, scene_count, api_key_input):
    api_key = api_key_input.strip() if api_key_input.strip() else GEMINI_API_KEY
    if not api_key:
        return None, "❌ Error: Gemini API Key missing!"
    if not prompt.strip():
        return None, "❌ Error: Please enter a creative prompt!"

    job_id = str(uuid.uuid4())[:6]
    work_dir = f"/tmp/studio_{job_id}"
    os.makedirs(work_dir, exist_ok=True)

    try:
        client = genai.Client(api_key=api_key)
        lang_instruction = "Hindi (Devanagari script)" if "Hindi" in language else "English"
        num_scenes = int(scene_count)

        sys_prompt = f"""
        You are an elite YouTube creative director. Create a {num_scenes}-scene viral video script on: '{prompt}'.
        Return ONLY a valid JSON array of {num_scenes} objects. Each object must have:
        - "badge": short tag like "01 / HOOK", "02 / FACT", "03 / POWER", "04 / SPEED", "05 / VERDICT"
        - "headline": punchy 3-5 word English title for screen
        - "subtext": short 6-10 word English/Hinglish subtitle summary
        - "narration": engaging spoken voiceover in {lang_instruction} (12-16 words)
        - "search_keyword": 2-word English noun to find a real background photo (e.g. "computer hardware", "gaming setup", "microchip")
        """

        models_to_try = ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-3-flash-preview"]
        response = None
        last_err = None
        for m_name in models_to_try:
            try:
                response = client.models.generate_content(model=m_name, contents=sys_prompt)
                if response and response.text:
                    break
            except Exception as e:
                last_err = e
                continue
        if not response:
            raise last_err

        raw_text = response.text.strip()
        if "```json" in raw_text:
            raw_text = raw_text.split("```json")[1].split("```").strip()
        elif "```" in raw_text:
            raw_text = raw_text.split("```").split("```")[0].strip()

        scenes = json.loads(raw_text)
        lang_code = "hi" if "Hindi" in language else "en"
        w, h = (720, 1280) if "9:16" in video_format else (1280, 720)
        scene_videos = []

        for idx, sc in enumerate(scenes):
            audio_path = os.path.join(work_dir, f"aud_{idx}.mp3")
            generate_voice(sc["narration"], lang_code, audio_path)
            dur = get_audio_duration(audio_path) + 0.35

            raw_img = os.path.join(work_dir, f"raw_{idx}.jpg")
            has_img = fetch_topic_image(sc.get("search_keyword", "technology"), raw_img)

            frame_img = os.path.join(work_dir, f"frame_{idx}.jpg")
            create_cinematic_frame(
                raw_img if has_img else None,
                sc.get("badge", f"0{idx+1} / SCENE"),
                sc.get("headline", "AI INSIGHT"),
                sc.get("subtext", ""),
                w, h, frame_img
            )

            clip_path = os.path.join(work_dir, f"clip_{idx}.mp4")
            # Smooth slow zoom motion + ultra fast low-RAM encoding
            frames = int(dur * 24)
            zoom_filter = f"zoompan=z='min(zoom+0.0012,1.12)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps=24"

            cmd = [
                FFMPEG_EXE, "-y",
                "-loop", "1", "-i", frame_img,
                "-i", audio_path,
                "-vf", zoom_filter,
                "-c:v", "libx264", "-t", str(dur),
                "-pix_fmt", "yuv420p",
                "-preset", "ultrafast",
                "-c:a", "aac", "-b:a", "128k",
                "-shortest", clip_path
            ]
            subprocess.run(cmd, check=True)
            scene_videos.append(clip_path)

        list_file = os.path.join(work_dir, "list.txt")
        with open(list_file, "w") as f:
            for sv in scene_videos:
                f.write(f"file '{sv}'\n")

        final_out = f"/tmp/studio_pro_{job_id}.mp4"
        subprocess.run([FFMPEG_EXE, "-y", "-f", "concat", "-safe", "0", "-i", list_file, "-c", "copy", final_out], check=True)

        return final_out, "✅ Studio Production Complete! Download your video below."

    except Exception as e:
        return None, f"❌ Error: {str(e)}"

# Higgsfield.ai Inspired Pure Dark Enterprise Theme
custom_css = """
body, .gradio-container { background-color: #09090B !important; color: #FFFFFF !important; font-family: 'Inter', sans-serif; }
.block, .panel { background-color: #141417 !important; border: 1px solid #27272A !important; border-radius: 16px !important; }
textarea, input { background-color: #1C1C21 !important; color: #FFFFFF !important; border: 1px solid #2E2E34 !important; border-radius: 10px !important; }
button.primary { background: #FFFFFF !important; color: #09090B !important; font-weight: 700 !important; border-radius: 10px !important; font-size: 16px !important; }
button.primary:hover { background: #E4E4E7 !important; }
label span { color: #A1A1AA !important; font-weight: 600 !important; }
"""

with gr.Blocks(title="AI Creative Studio", css=custom_css) as demo:
    gr.Markdown("""
    <div style="padding: 10px 0;">
        <span style="color: #A1A1AA; font-size: 14px; font-weight: 600;">AutoClip AI / Studio</span>
        <h1 style="font-size: 32px; font-weight: 800; letter-spacing: -0.5px; margin: 6px 0; color: #FFFFFF;">
            AI CREATIVE PRODUCTION STUDIO
        </h1>
        <p style="color: #A1A1AA; font-size: 15px; margin: 0;">
            Generate cinema-grade YouTube & Shorts videos with automated scripting, real visuals, motion, and voiceover.
        </p>
    </div>
    """)

    with gr.Group():
        prompt_box = gr.Textbox(
            label="CREATIVE PROMPT",
            lines=3,
            placeholder="Describe your video idea (e.g., Gaming PC mein NVMe SSD lagane ke 3 sabse bade fayde)..."
        )
        with gr.Row():
            lang = gr.Radio(["Hindi", "English"], value="Hindi", label="VOICEOVER LANGUAGE")
            fmt = gr.Radio(["9:16 (Shorts)", "16:9 (YouTube)"], value="9:16 (Shorts)", label="ASPECT RATIO")
            scenes_dd = gr.Dropdown(["3", "4", "5"], value="4", label="SCENE COUNT")

        with gr.Accordion("⚙️ Studio API Settings", open=False):
