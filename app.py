import os, json, uuid, textwrap, subprocess, urllib.parse, requests
from gtts import gTTS
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter
import gradio as gr
import imageio_ffmpeg
from google import genai

FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")

def call_gemini(prompt_text, api_key):
    client = genai.Client(api_key=api_key)
    for m in ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-3-flash-preview"]:
        try:
            res = client.models.generate_content(model=m, contents=prompt_text)
            if res and res.text:
                return res.text.strip()
        except Exception as e:
            last_err = e
    raise last_err

def get_audio_dur(path):
    res = subprocess.run([FFMPEG_EXE, "-i", path], stderr=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    for line in res.stderr.splitlines():
        if "Duration:" in line:
            h, m, s = line.split("Duration:")[1].split(",")[0].strip().split(":")
            return float(h)*3600 + float(m)*60 + float(s)
    return 4.0

def fetch_img(kw, out_p):
    try:
        u = f"https://wikipedia.org{urllib.parse.quote(kw)}&gsrnamespace=6&gsrlimit=3&prop=imageinfo&iiprop=url&format=json"
        r = requests.get(u, headers={"User-Agent": "StudioApp/1.0"}, timeout=8).json()
        for p in r.get("query", {}).get("pages", {}).values():
            iu = p.get("imageinfo", [{}])[0].get("url", "")
            if iu.lower().endswith((".jpg", ".jpeg", ".png")):
                with open(out_p, "wb") as f:
                    f.write(requests.get(iu, headers={"User-Agent": "StudioApp/1.0"}, timeout=10).content)
                return True
    except:
        pass
    return False

def make_frame(raw_img, badge, head, sub, wm, theme, w, h, out_img):
    themes = {
        "Royal Blue": ((15, 32, 75), (255, 215, 0), (255, 255, 255)),
        "Clean Light": ((245, 247, 250), (37, 99, 235), (15, 23, 42)),
        "Midnight Tech": ((18, 20, 28), (56, 189, 248), (255, 255, 255)),
        "Emerald Pro": ((12, 48, 38), (52, 211, 153), (255, 255, 255)),
    }
    bg_c, acc_c, txt_c = themes.get(theme, themes["Royal Blue"])
    if raw_img and os.path.exists(raw_img) and theme != "Clean Light":
        try:
            bg = ImageEnhance.Brightness(Image.open(raw_img).convert("RGB").resize((w, h)).filter(ImageFilter.GaussianBlur(2))).enhance(0.4)
        except:
            bg = Image.new("RGB", (w, h), bg_c)
    else:
        bg = Image.new("RGB", (w, h), bg_c)
    draw = ImageDraw.Draw(bg)
    draw.rounded_rectangle([40, 40, w - 40, h - 40], radius=24, outline=acc_c, width=5)
    fb, fh, fs = ImageFont.load_default(size=28), ImageFont.load_default(size=54), ImageFont.load_default(size=32)
    draw.text((75, 75), badge.upper(), fill=acc_c, font=fb)
    y = int(h * 0.35)
    for line in textwrap.wrap(head.upper(), width=18 if w < h else 32):
        draw.text((75, y), line, fill=txt_c, font=fh)
        y += 68
    y += 20
    scol = (71, 85, 105) if theme == "Clean Light" else (210, 215, 225)
    for line in textwrap.wrap(sub, width=28 if w < h else 48):
        draw.text((75, y), line, fill=scol, font=fs)
        y += 44
    draw.text((75, h - 95), (wm.strip() or "AUTO VIDEO STUDIO").upper(), fill=acc_c, font=fb)
    bg.save(out_img)

def ai_video_gen(prompt, lang, fmt, scenes_n, theme, wm, speed, key_in):
    key = key_in.strip() or GEMINI_API_KEY
    if not key or not prompt.strip():
        return None, "❌ Topic aur Gemini API Key dalein!"
    jid = str(uuid.uuid4())[:6]
    wdir = f"/tmp/v_{jid}"
    os.makedirs(wdir, exist_ok=True)
    try:
        lstr = "Hindi (Devanagari script)" if "Hindi" in lang else "English"
        sp = f"Create a {int(scenes_n)}-scene YouTube script on '{prompt}'. Return ONLY valid JSON array with keys: badge, headline (3-5 English words), subtext (6-10 words), narration (12-16 words in {lstr}), search_keyword (2 English words)."
        raw = call_gemini(sp, key)
        if "```" in raw:
            raw = raw.split("```")[1].replace("json", "", 1).strip()
        scenes = json.loads(raw)
        w, h = (720, 1280) if "9:16" in fmt else (1280, 720)
        clips = []
        for i, sc in enumerate(scenes):
            aud = os.path.join(wdir, f"a_{i}.mp3")
            gTTS(text=sc["narration"], lang="hi" if "Hindi" in lang else "en", slow=(speed == "Slow")).save(aud)
            faud = os.path.join(wdir, f"af_{i}.mp3") if speed == "Fast (1.2x)" else aud
            if speed == "Fast (1.2x)":
                subprocess.run([FFMPEG_EXE, "-y", "-i", aud, "-filter:a", "atempo=1.2", faud], check=True)
            dur = get_audio_dur(faud) + 0.35
            rimg, fimg, cpath = os.path.join(wdir, f"r_{i}.jpg"), os.path.join(wdir, f"f_{i}.jpg"), os.path.join(wdir, f"c_{i}.mp4")
            ok = fetch_img(sc.get("search_keyword", "technology"), rimg)
            make_frame(rimg if ok else None, sc.get("badge", f"0{i+1}"), sc.get("headline", ""), sc.get("subtext", ""), wm, theme, w, h, fimg)
            zf = f"zoompan=z='min(zoom+0.0012,1.10)':d={int(dur*24)}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps=24"
            subprocess.run([FFMPEG_EXE, "-y", "-loop", "1", "-i", fimg, "-i", faud, "-vf", zf, "-c:v", "libx264", "-t", str(dur), "-pix_fmt", "yuv420p", "-preset", "ultrafast", "-c:a", "aac", "-b:a", "128k", "-shortest", cpath], check=True)
            clips.append(cpath)
        lf = os.path.join(wdir, "list.txt")
        with open(lf, "w") as f:
            f.writelines([f"file '{c}'\n" for c in clips])
        out = f"/tmp/final_{jid}.mp4"
        subprocess.run([FFMPEG_EXE, "-y", "-f", "concat", "-safe", "0", "-i", lf, "-c", "copy", out], check=True)
        return out, "✅ Pro Video taiyar hai! Download karein."
    except Exception as e:
        return None, f"❌ Error: {str(e)}"

def clip_merge(v1, v2, v3, sec, fmt):
    files = [v for v in [v1, v2, v3] if v]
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
            f.writelines([f"file '{c}'\n" for c in clips])
        out = f"/tmp/merged_{jid}.mp4"
        subprocess.run([FFMPEG_EXE, "-y", "-f", "concat", "-safe", "0", "-i", lf, "-c", "copy", out], check=True)
        return out, "✅ Videos merge ho gaye!"
    except Exception as e:
        return None, f"❌ Error: {str(e)}"

def seo_gen(topic, key_in):
    key = key_in.strip() or GEMINI_API_KEY
    if not key or not topic.strip():
        return "❌ Topic aur API Key dalein!"
    try:
        return call_gemini(f"Write 3 viral YouTube titles, a short description, and 15 trending hashtags for: '{topic}'", key)
    except Exception as e:
        return f"❌ Error: {str(e)}"

t1 = gr.Interface(ai_video_gen, [gr.Textbox(label="Topic / Prompt", lines=2), gr.Radio(["Hindi", "English"], value="Hindi", label="Language"), gr.Radio(["9:16 (Shorts)", "16:9 (YouTube)"], value="9:16 (Shorts)", label="Size"), gr.Dropdown(["3", "4", "5"], value="4", label="Scenes"), gr.Dropdown(["Royal Blue", "Clean Light", "Midnight Tech", "Emerald Pro"], value="Royal Blue", label="Theme"), gr.Textbox(label="Channel Watermark"), gr.Radio(["Normal", "Fast (1.2x)", "Slow"], value="Normal", label="Voice Speed"), gr.Textbox(label="Gemini API Key", type="password", value=GEMINI_API_KEY)], [gr.Video(label="Generated Video"), gr.Textbox(label="Status")])
t2 = gr.Interface(clip_merge, [gr.Video(label="Video 1"), gr.Video(label="Video 2"), gr.Video(label="Video 3"), gr.Slider(3, 30, value=10, step=1, label="Seconds"), gr.Radio(["9:16 (Shorts)", "16:9 (YouTube)"], value="9:16 (Shorts)", label="Format")], [gr.Video(label="Merged Video"), gr.Textbox(label="Status")])
t3 = gr.Interface(seo_gen, [gr.Textbox(label="YouTube Topic"), gr.Textbox(label="Gemini API Key", type="password", value=GEMINI_API_KEY)], [gr.Textbox(label="Titles, Description & Tags", lines=10)])

demo = gr.TabbedInterface([t1, t2, t3], ["✨ AI Video Creator", "✂️ Video Clipper", "📈 YouTube SEO"], title="🎬 AutoClip AI — All-in-One Studio")
demo.queue(default_concurrency_limit=1).launch(server_name="0.0.0.0", server_port=int(os.environ.get("PORT", 7860)), theme=gr.themes.Soft())
