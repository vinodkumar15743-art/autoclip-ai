import os, json, uuid, time, textwrap, threading, subprocess, requests
from PIL import Image, ImageDraw, ImageFont, ImageEnhance
from gtts import gTTS
import gradio as gr
import imageio_ffmpeg
from google import genai

FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")

STATE_DIR = "/tmp/vinod_studio_state"
os.makedirs(STATE_DIR, exist_ok=True)
LAST_VIDEO_FILE = os.path.join(STATE_DIR, "latest_master.mp4")

job_state = {
    "running": False,
    "status": "ℹ️ Ready! Script dalein aur 'Generate Video' dabayein.",
    "video_path": LAST_VIDEO_FILE if os.path.exists(LAST_VIDEO_FILE) else None
}

def make_voice(text, lang_code, out_path):
    gTTS(text=text, lang=lang_code, slow=False).save(out_path)

def get_dur(path):
    res = subprocess.run([FFMPEG_EXE, "-i", path], stderr=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    for line in res.stderr.splitlines():
        if "Duration:" in line:
            h, m, s = line.split("Duration:")[1].split(",")[0].strip().split(":")
            return float(h)*3600 + float(m)*60 + float(s)
    return 4.0

def fetch_wiki_hd_image(topic_title, out_jpg):
    headers = {"User-Agent": "VinodPCStudio/6.0 (vinod@example.com)"}
    wiki_api = "https://" + "en.wikipedia.org/w/api.php"
    try:
        params = {"action": "query", "titles": topic_title, "prop": "pageimages", "pithumbsize": "1280", "format": "json"}
        r = requests.get(wiki_api, params=params, headers=headers, timeout=10).json()
        for p in r.get("query", {}).get("pages", {}).values():
            u = p.get("thumbnail", {}).get("source", "")
            if u:
                with open(out_jpg, "wb") as f:
                    f.write(requests.get(u, headers=headers, timeout=12).content)
                return True

        s_params = {"action": "query", "generator": "search", "gsrsearch": topic_title, "gsrlimit": "3", "prop": "pageimages", "pithumbsize": "1280", "format": "json"}
        sr = requests.get(wiki_api, params=s_params, headers=headers, timeout=10).json()
        for p in sr.get("query", {}).get("pages", {}).values():
            u = p.get("thumbnail", {}).get("source", "")
            if u:
                with open(out_jpg, "wb") as f:
                    f.write(requests.get(u, headers=headers, timeout=12).content)
                return True
    except:
        pass
    return False

def make_overlay(caption, brand, w, h, out_png):
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    try:
        fb = ImageFont.load_default(size=26)
        fc = ImageFont.load_default(size=36 if w < h else 40)
    except:
        fb = fc = ImageFont.load_default()

    b_txt = brand.strip().upper() or "VINOD PC SOLUTIONS"
    d.rounded_rectangle([35, 35, 35 + len(b_txt)*16 + 30, 88], radius=10, fill=(15, 23, 42, 215))
    d.text((50, 48), b_txt, fill=(250, 204, 21, 255), font=fb)

    lines = textwrap.wrap(caption, width=26 if w < h else 46)
    bh = len(lines) * 48 + 30
    ys = h - bh - 65
    d.rounded_rectangle([40, ys, w - 40, ys + bh], radius=14, fill=(0, 0, 0, 205))
    yt = ys + 15
    for line in lines:
        bbox = d.textbbox((0, 0), line, font=fc)
        tw = bbox[2] - bbox[0]
        d.text(((w - tw) // 2, yt), line, fill=(255, 255, 255, 255), font=fc)
        yt += 46
    ov.save(out_png)

def background_worker(script_prompt, lang, fmt, scenes_count, brand_name, key):
    jid = str(uuid.uuid4())[:6]
    wdir = f"/tmp/yt_{jid}"
    os.makedirs(wdir, exist_ok=True)
    try:
        job_state["status"] = "⏳ 5% - Gemini AI se script aur scenes taiyar ho rahe hain..."
        client = genai.Client(api_key=key)
        lstr = "Hindi (Devanagari script)" if "Hindi" in lang else "English"
        n = int(scenes_count)
        sys_p = f"""You are a YouTube Tech Video Director. Convert this topic/script into {n} engaging scenes: '{script_prompt}'.
Return ONLY a valid JSON array of {n} objects. Each object MUST have:
- "narration": energetic YouTuber voiceover in {lstr} (12-16 words)
- "caption": short punchy English/Hinglish on-screen subtitle (5-8 words)
- "wiki_topic": exact English Wikipedia article title for real hardware photo (e.g. "Motherboard", "Central processing unit", "Random-access memory", "Solid-state drive", "Graphics processing unit", "Power supply unit", "Computer cooling", "Gaming computer")"""

        res = client.models.generate_content(model="gemini-3.5-flash-lite", contents=sys_p)
        raw = res.text.strip()
        if "```" in raw:
            raw = raw.split("```")[1].replace("json", "", 1).strip()
        scenes = json.loads(raw)

        w, h = (720, 1280) if "9:16" in fmt else (1280, 720)
        lcode = "hi" if "Hindi" in lang else "en"
        clips = []

        for i, sc in enumerate(scenes):
            pct = int(15 + (i * (75 / n)))
            job_state["status"] = f"⏳ {pct}% - Scene {i+1}/{n} ban raha hai (Screen lock hone par bhi kaam chalta rahega)..."

            aud = os.path.join(wdir, f"a_{i}.mp3")
            make_voice(sc["narration"], lcode, aud)
            dur = get_dur(aud) + 0.3

            ov_png = os.path.join(wdir, f"ov_{i}.png")
            make_overlay(sc.get("caption", ""), brand_name, w, h, ov_png)

            raw_jpg = os.path.join(wdir, f"raw_{i}.jpg")
            hd_jpg = os.path.join(wdir, f"hd_{i}.jpg")
            ok = fetch_wiki_hd_image(sc.get("wiki_topic", "Motherboard"), raw_jpg)

            if ok:
                img = Image.open(raw_jpg).convert("RGB").resize((w, h), Image.Resampling.LANCZOS)
                ImageEnhance.Contrast(img).enhance(1.15).save(hd_jpg)
            else:
                Image.new("RGB", (w, h), (15, 23, 42)).save(hd_jpg)

            sync_vid = os.path.join(wdir, f"s_{i}.mp4")
            frs = int(dur * 25)
            vf = f"[0:v]zoompan=z='min(zoom+0.0012,1.12)':d={frs}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps=25[bg];[bg][1:v]overlay=0:0[v]"
            subprocess.run([
                FFMPEG_EXE, "-y", "-loop", "1", "-i", hd_jpg, "-i", ov_png, "-i", aud,
                "-filter_complex", vf, "-map", "[v]", "-map", "2:a",
                "-t", str(dur), "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "128k", "-shortest", sync_vid
            ], check=True)
            clips.append(sync_vid)

        job_state["status"] = "⏳ 92% - Final YouTube Video merge ho raha hai..."
        lf = os.path.join(wdir, "list.txt")
        with open(lf, "w") as f:
            f.writelines([f"file '{c}'\n" for c in clips])

        subprocess.run([FFMPEG_EXE, "-y", "-f", "concat", "-safe", "0", "-i", lf, "-c", "copy", LAST_VIDEO_FILE], check=True)
        job_state["video_path"] = LAST_VIDEO_FILE
        job_state["status"] = "✅ 100% Complete! Video ban kar taiyar hai. Niche se download karein."
    except Exception as e:
        job_state["status"] = f"❌ Error: {str(e)}"
    finally:
        job_state["running"] = False

def start_and_watch(script_prompt, lang, fmt, scenes_count, brand_name, api_key_in):
    key = api_key_in.strip() or GEMINI_API_KEY
    if not key or not script_prompt.strip():
        yield job_state["video_path"], job_state["video_path"], "❌ Topic/Script aur Gemini API Key dalein!"
        return

    if not job_state["running"]:
        job_state["running"] = True
        job_state["status"] = "🚀 Background Job Shuru Ho Gaya..."
        t = threading.Thread(target=background_worker, args=(script_prompt, lang, fmt, scenes_count, brand_name, key), daemon=True)
        t.start()

    while job_state["running"]:
        yield job_state["video_path"], job_state["video_path"], job_state["status"]
        time.sleep(2)

    yield job_state["video_path"], job_state["video_path"], job_state["status"]

def check_status():
    v = LAST_VIDEO_FILE if (os.path.exists(LAST_VIDEO_FILE) and not job_state["running"]) else job_state["video_path"]
    return v, v, job_state["status"]

wake_lock_js = """
async () => {
    try {
        if ('wakeLock' in navigator) {
            await navigator.wakeLock.request('screen');
        }
    } catch (e) {}
}
"""

with gr.Blocks(title="AutoClip AI Studio") as demo:
    gr.Markdown("# 🎬 AutoClip AI — Background-Safe YouTube Video Studio")
    gr.Markdown("Ab phone ki screen band hone par bhi video banta rahega. App kholte hi taiyar video apne aap screen par aa jayega.")

    script_in = gr.Textbox(label="Video Topic ya Gaming PC Script Paste Karein", lines=4)
    with gr.Row():
        lang_in = gr.Radio(["Hindi", "English"], value="Hindi", label="Voice Language")
        fmt_in = gr.Radio(["16:9 (YouTube)", "9:16 (Shorts)"], value="16:9 (YouTube)", label="Video Size")
        scenes_in = gr.Dropdown(["3", "4", "5", "6"], value="6", label="Total Scenes")

    with gr.Row():
        brand_in = gr.Textbox(label="Channel Name / Watermark", value="VINOD PC SOLUTIONS")
        key_in = gr.Textbox(label="Gemini API Key", type="password", value=GEMINI_API_KEY)

    with gr.Row():
        gen_btn = gr.Button("🚀 Generate Video (Background Safe)", variant="primary")
        sync_btn = gr.Button("🔄 Check Progress / Load Ready Video")

    status_out = gr.Textbox(label="Live Progress Status", value=job_state["status"], interactive=False)
    vid_out = gr.Video(label="Final YouTube Video Preview")
    file_out = gr.File(label="📥 Direct Download Video (One-Tap Save)")

    gen_btn.click(fn=start_and_watch, inputs=[script_in, lang_in, fmt_in, scenes_in, brand_in, key_in], outputs=[vid_out, file_out, status_out], js=wake_lock_js)
    sync_btn.click(fn=check_status, inputs=None, outputs=[vid_out, file_out, status_out])
    demo.load(fn=check_status, inputs=None, outputs=[vid_out, file_out, status_out])

demo.queue().launch(server_name="0.0.0.0", server_port=int(os.environ.get("PORT", 7860)))
