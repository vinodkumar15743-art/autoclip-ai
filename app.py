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
    models = ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-3-flash-preview"]
    last_err = None
    for m in models:
        try:
            res = client.models.generate_content(model=m, contents=prompt_text)
            if res and res.text:
                return res.text.strip()
        except Exception as e:
            last_err = e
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
        q = urllib.parse.quote(keyword)
        url = f"https://wikipedia.org{q}&gsrnamespace=6&gsrlimit=3&prop=imageinfo&iiprop=url&format=json"
        headers = {"User-Agent": "AutoVideoStudio/1.0"}
        r = requests.get(url, headers=headers, timeout=8).json()
        for p in r.get("query", {}).get("pages", {}).values():
            img_u = p.get("imageinfo", [{}])[0].get("url", "")
            if img_u.lower().endswith((".jpg", ".jpeg", ".png")):
                data = requests.get(img_u, headers=headers, timeout=10).content
                with open(out_path, "wb") as f:
                    f.write(data)
                return True
    except:
        pass
    return False

def create_styled_frame(raw_img, badge, headline, subtext, watermark, theme, w, h, out_img):
    themes = {
        "Royal Blue": ((15, 32, 75), (255, 215, 0), (255, 255, 255)),
        "Clean Light": ((245, 247, 250), (37, 99, 235), (15, 23, 42)),
        "Midnight Tech": ((18, 20, 28), (56, 189, 248), (255, 255, 255)),
        "Emerald Pro": ((12, 48, 38), (52, 211, 153), (255, 255, 255)),
    }
    bg_col, accent_col, text_col = themes.get(theme, themes["Royal Blue"])

    if raw_img and os.path.exists(raw_img) and theme != "Clean Light":
        try:
            bg = Image.open(raw_img).convert("RGB").resize((w, h), Image.Resampling.LANCZOS)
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
        f_badge = ImageFont.load_default(size=30)
        f_head = ImageFont.load_default(size=58 if w < h else 64)
        f_sub = ImageFont.load_default(size=34 if w < h else 38)
    except:
        f_badge = f_head = f_sub = ImageFont.load_default()

    draw.text((pad + 35, pad + 35), badge.upper(), fill=accent_col, font=f_badge)

    y = int(h * 0.35)
    for line in textwrap.wrap(headline.upper(), width=18 if w < h else 32):
        draw.text((pad + 35, y), line, fill=text_col, font=f_head)
        y += 72

    y += 25
    sub_col = (71, 85, 105) if theme == "Clean Light" else (210, 215, 225)
    for line in textwrap.wrap(subtext, width=28 if w < h else 48):
        draw.text((pad + 35, y), line, fill=sub_col, font=f_sub)
        y += 46

    wm = watermark.strip() if watermark.strip() else "AUTO VIDEO STUDIO"
    draw.text((pad + 35, h - pad - 55), wm.upper(), fill=accent_col, font=f_badge)
    bg.save(out_img)

def generate_script(prompt, language, scenes_count, api_key_in):
    key = api_key_in.strip() if api_key_in.strip() else GEMINI_API_KEY
    if not key or not prompt.strip():
        return "", "❌ Topic aur Gemini API Key dalein!"
    try:
        lang_str = "Hindi (Devanagari script)" if "Hindi" in language else "English"
        n = int(scenes_count)
        sp = f"""Create a {n}-scene YouTube video script on: '{prompt}'.
Return ONLY a valid JSON array of {n} objects with keys:
"badge" (e.g. "01 / HOOK"), "headline" (3-5 words English), "subtext" (6-10 words), "narration" (12-16 words in {lang_str}), "search_keyword" (2 English words)."""
        raw = call_gemini(sp, key)
        if "```json" in raw:
            raw = raw.split("```json")[1].split("```")[0].strip()
        elif "```" in raw:
            raw = raw.split("```")[1].split("```")[0].strip()
        parsed = json.loads(raw)
        return json.dumps(parsed, indent=2, ensure_ascii=False), "✅ Script taiyar hai! Ab 'Create Final Video' dabayein."
    except Exception as e:
        return "", f"❌ Error: {str(e)}"

def create_video(script_json, language, fmt, theme, watermark, speed):
    if not script_json.strip():
        return None, "❌ Pehle 'Generate Script' button dabayein!"
    jid = str(uuid.uuid4())[:6]
    wdir = f"/tmp/v_{jid}"
    os.makedirs(wdir, exist_ok=True)
    try:
        scenes = json.loads(script_json)
        lcode = "hi" if "Hindi" in language else "en"
        w, h = (720, 1280) if "9:16" in fmt else (1280, 720)
        clips = []
        for i, sc in enumerate(scenes):
            aud = os.path.join(wdir, f"a_{i}.mp3")
            gTTS(text=sc["narration"], lang=lcode, slow=(speed == "Slow")).save(aud)
            faud = aud
            if speed == "Fast (1.2x)":
                faud = os.path.join(wdir, f"af_{i}.mp3")
                subprocess.run([FFMPEG_EXE, "-y", "-i", aud, "-filter:a", "atempo=1.2", faud], check=True)
            dur = get_audio_duration(faud) + 0.35
            rimg = os.path.join(wdir, f"r_{i}.jpg")
            ok = fetch_topic_image(sc.get("search_keyword", "technology"), rimg)
            fimg = os.path.join(wdir, f"f_{i}.jpg")
            create_styled_frame(rimg if ok else None, sc.get("badge", f"0{i+1}"), sc.get("headline", ""), sc.get("subtext", ""), watermark, theme, w, h, fimg)
            cpath = os.path.join(wdir, f"c_{i}.mp4")
            frs = int(dur * 24)
            zf = f"zoompan=z='min(zoom+0.0012,1.10)':d={frs}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps=24"
            subprocess.run([FFMPEG_EXE, "-y", "-loop", "1", "-i", fimg, "-i", faud, "-vf", zf, "-c:v", "libx264", "-t", str(dur), "-pix_fmt", "yuv420p", "-preset", "ultrafast", "-c:a", "aac", "-b:a", "128k", "-shortest", cpath], check=True)
            clips.append(cpath)
        lf = os.path.join(wdir, "list.txt")
        with open(lf, "w") as f:
            for c in clips:
                f.write(f"file '{c}'\n")
        out = f"/tmp/final_{jid}.mp4"
        subprocess.run([FFMPEG_EXE, "-y", "-f", "concat", "-safe", "0", "-i", lf, "-c", "copy", out], check=True)
        return out, "✅ Video taiyar hai! Download karein."
    except Exception as e:
        return None, f"❌ Error: {str(e)}"

def merge_clips(v1, v2, v3, sec, fmt):
    files = [v for v in [v1, v2, v3] if v is not None]
    if not files:
        return None, "❌ Kam se kam ek video upload karein!"
    jid = str(uuid.uuid4())[:6]
    wdir = f"/tmp/m_{jid}"
    os.makedirs(wdir, exist_ok=True)
    try:
        clips = []
        vf = "scale=-2:480,crop=270:480" if "9:16" in fmt else "scale=-2:480"
        for i, vp in enumerate(files):
            oc = os.path.join(wdir, f"c_{i}.mp4")
            subprocess.run([FFMPEG_EXE, "-y", "-i", vp, "-t", str(int(sec)), "-vf", vf, "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28", "-c:a", "aac", "-b:a", "96k", oc], check=True)
            clips.append(oc)
        lf = os.path.join(wdir, "list.txt")
        with open(lf, "w") as f:
            for c in clips:
                f.write(f"file '{c}'\n")
        out = f"/tmp/merged_{jid}.mp4"
        subprocess.run([FFMPEG_EXE, "-y", "-f", "concat", "-safe", "0", "-i", lf, "-c", "copy", out], check=True)
        return out, "✅ Videos merge ho gaye!"
    except Exception as e:
        return None, f"❌ Error: {str(e)}"

def make_seo(topic, api_key_in):
    key = api_key_in.strip() if api_key_in.strip() else GEMINI_API_KEY
    if not key or not topic.strip():
        return "❌ Topic aur API Key dalein!"
    try:
        return call_gemini(f"Write 3 viral YouTube titles, a short description, and 15 trending hashtags for: '{topic}'", key)
    except Exception as e:
        return f"❌ Error: {str(e)}"

tab1 = gr.Interface(
    fn=lambda p, l, f, s, t, w, sp, k: render_video(generate_script(p, l, s, k)[0], l, f, t, w, sp),
    inputs=[
        gr.Textbox(label="Video Topic / Prompt", lines=2, placeholder="Jaise: Gaming PC mein NVMe SSD lagane ke 3 bade fayde..."),
        gr.Radio(["Hindi", "English"], value="Hindi", label="Language"),
        gr.Radio(["9:16 (Shorts)", "16:9 (YouTube)"], value="9:16 (Shorts)", label="Size"),
        gr.Dropdown(["3", "4", "5"], value="4", label="Scenes"),
        gr.Dropdown(["Royal Blue", "Clean Light", "Midnight Tech", "Emerald Pro"], value="Royal Blue", label="Theme"),
        gr.Textbox(label="Channel Watermark", placeholder="e.g. VINOD IT SOLUTION"),
        gr.Radio(["Normal", "Fast (1.2x)", "Slow"], value="Normal", label="Voice Speed"),
        gr.Textbox(label="Gemini API Key (Optional if set in Render)", type="password", value=GEMINI_API_KEY)
    ],
    outputs=[gr.Video(label="Generated Video"), gr.Textbox(label="Status")],
    title="AI Prompt-to-Video"
)

tab2 = gr.Interface(
    fn=merge_clips,
    inputs=[
        gr.Video(label="Video 1"),
        gr.Video(label="Video 2"),
        gr.Video(label="Video 3"),
