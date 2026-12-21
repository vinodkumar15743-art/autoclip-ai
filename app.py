import os, json, uuid, time, textwrap, threading, subprocess, requests
from PIL import Image, ImageDraw, ImageFont, ImageEnhance
from gtts import gTTS
import gradio as gr
import imageio_ffmpeg
from google import genai
from google.genai import types

FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
RENDER_URL = os.environ.get("RENDER_EXTERNAL_URL", "")
LAST_VIDEO = "/tmp/latest_master.mp4"

state = {
    "run": False,
    "msg": "ℹ️ Ready! Topic dalein aur Generate dabayein.",
    "vid": LAST_VIDEO if os.path.exists(LAST_VIDEO) else None
}

def keep_alive_loop():
    port = os.environ.get("PORT", "7860")
    while True:
        time.sleep(30)
        if state["run"]:
            try:
                if RENDER_URL:
                    requests.get(RENDER_URL, timeout=5)
                requests.get(f"http://127.0.0.1:{port}", timeout=5)
            except:
                pass

threading.Thread(target=keep_alive_loop, daemon=True).start()

def get_dur(p):
    r = subprocess.run([FFMPEG_EXE, "-i", p], stderr=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    for l in r.stderr.splitlines():
        if "Duration:" in l:
            h, m, s = l.split("Duration:")[1].split(",")[0].strip().split(":")
            return float(h)*3600 + float(m)*60 + float(s)
    return 4.0

def generate_veo_clip(client, visual_prompt, aspect, out_mp4):
    try:
        ar = "9:16" if "9:16" in aspect else "16:9"
        op = client.models.generate_videos(
            model="veo-3.1-fast-generate-preview",
            prompt=visual_prompt,
            config=types.GenerateVideosConfig(aspect_ratio=ar)
        )
        for _ in range(36):
            if op.done:
                break
            time.sleep(5)
            op = client.operations.get(op)
        if op.done and op.response and op.response.generated_videos:
            vid_file = op.response.generated_videos[0].video
            client.files.download(file=vid_file)
            vid_file.save(out_mp4)
            return True
    except Exception as e:
        print("Veo Error (switching to fallback):", e)
    return False

def fetch_img(title, out_j):
    hdr = {"User-Agent": "VinodPCStudio/9.0 (vinod@example.com)"}
    api = "https://" + "en.wikipedia.org/w/api.php"
    try:
        for prm in [
            {"action": "query", "titles": title, "prop": "pageimages", "pithumbsize": "1280", "format": "json"},
            {"action": "query", "generator": "search", "gsrsearch": title, "gsrlimit": "3", "prop": "pageimages", "pithumbsize": "1280", "format": "json"}
        ]:
            r = requests.get(api, params=prm, headers=hdr, timeout=10).json()
            for p in r.get("query", {}).get("pages", {}).values():
                u = p.get("thumbnail", {}).get("source", "")
                if u:
                    open(out_j, "wb").write(requests.get(u, headers=hdr, timeout=12).content)
                    return True
    except:
        pass
    return False

def make_ov(cap, brand, w, h, out_p):
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    fb = ImageFont.load_default(size=26)
    fc = ImageFont.load_default(size=36 if w < h else 40)
    bt = (brand.strip() or "VINOD PC SOLUTIONS").upper()
    d.rounded_rectangle([35, 35, 65 + len(bt)*16, 88], radius=10, fill=(15, 23, 42, 215))
    d.text((50, 48), bt, fill=(250, 204, 21, 255), font=fb)
    lines = textwrap.wrap(cap, width=26 if w < h else 46)
    bh = len(lines)*48 + 30
    ys = h - bh - 65
    d.rounded_rectangle([40, ys, w - 40, ys + bh], radius=14, fill=(0, 0, 0, 205))
    yt = ys + 15
    for l in lines:
        tw = d.textbbox((0, 0), l, font=fc)[2]
        d.text(((w - tw)//2, yt), l, fill=(255, 255, 255, 255), font=fc)
        yt += 46
    ov.save(out_p)

def worker(script, lang, fmt, sc_n, brand, engine_mode, key):
    wdir = f"/tmp/yt_{str(uuid.uuid4())[:6]}"
    os.makedirs(wdir, exist_ok=True)
    try:
        state["msg"] = "⏳ 5% - Gemini AI scenes aur visual prompts bana raha hai..."
        client = genai.Client(api_key=key)
        lstr = "Hindi (Devanagari script)" if "Hindi" in lang else "English"
        n = int(sc_n)
        sp = (
            f"Break this topic into {n} video scenes: '{script}'. "
            f"Return ONLY a JSON array of {n} objects with keys: "
            f"narration (12-16 words in {lstr}), "
            f"caption (5-8 English words for subtitle), "
            f"visual_prompt (detailed cinematic English video prompt for AI video generator, e.g. 'Close up cinematic shot of installing Ryzen CPU onto motherboard in RGB gaming PC studio lighting'), "
            f"wiki_topic (single English Wikipedia title like Motherboard, Central processing unit, Graphics processing unit)."
        )
        raw = client.models.generate_content(model="gemini-3.5-flash-lite", contents=sp).text.strip()
        fence = chr(96) * 3
        if fence in raw:
            raw = raw.split(fence)[1].replace("json", "", 1).strip()
        scenes = json.loads(raw)

        w, h = (720, 1280) if "9:16" in fmt else (1280, 720)
        clips = []
        use_veo = "Veo" in engine_mode

        for i, sc in enumerate(scenes):
            pct = int(12 + i * (78 / n))
            aud = f"{wdir}/a_{i}.mp3"
            gTTS(text=sc["narration"], lang="hi" if "Hindi" in lang else "en").save(aud)
            dur = get_dur(aud) + 0.3

            ovp = f"{wdir}/ov_{i}.png"
            sv = f"{wdir}/s_{i}.mp4"
            veo_mp4 = f"{wdir}/veo_{i}.mp4"
            make_ov(sc.get("caption", ""), brand, w, h, ovp)

            got_real_video = False
            if use_veo:
                state["msg"] = f"⏳ {pct}% - Scene {i+1}/{n}: Google Veo se asli video clip ban rahi hai..."
                got_real_video = generate_veo_clip(client, sc.get("visual_prompt", script), fmt, veo_mp4)

            if got_real_video:
                vf = f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps=25[bg];[bg][1:v]overlay=0:0[v]"
                subprocess.run([
                    FFMPEG_EXE, "-y", "-stream_loop", "-1", "-i", veo_mp4, "-i", ovp, "-i", aud,
                    "-filter_complex", vf, "-map", "[v]", "-map", "2:a", "-t", str(dur),
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "128k", "-shortest", sv
                ], check=True)
            else:
                state["msg"] = f"⏳ {pct}% - Scene {i+1}/{n}: HD Motion scene render ho raha hai..."
                rj, hdj = f"{wdir}/r_{i}.jpg", f"{wdir}/h_{i}.jpg"
                if fetch_img(sc.get("wiki_topic", "Motherboard"), rj):
                    ImageEnhance.Contrast(Image.open(rj).convert("RGB").resize((w, h))).enhance(1.15).save(hdj)
                else:
                    Image.new("RGB", (w, h), (15, 23, 42)).save(hdj)
                vf = f"[0:v]zoompan=z='min(zoom+0.0012,1.12)':d={int(dur*25)}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps=25[bg];[bg][1:v]overlay=0:0[v]"
                subprocess.run([
                    FFMPEG_EXE, "-y", "-loop", "1", "-i", hdj, "-i", ovp, "-i", aud,
                    "-filter_complex", vf, "-map", "[v]", "-map", "2:a", "-t", str(dur),
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "128k", "-shortest", sv
                ], check=True)

            clips.append(sv)

        state["msg"] = "⏳ 94% - Sabhi scenes ko jodkar Final MP4 Export ho rahi hai..."
        lf = f"{wdir}/list.txt"
        open(lf, "w").writelines([f"file '{c}'\n" for c in clips])
        subprocess.run([FFMPEG_EXE, "-y", "-f", "concat", "-safe", "0", "-i", lf, "-c", "copy", LAST_VIDEO], check=True)
        state["vid"] = LAST_VIDEO
        state["msg"] = "✅ Video taiyar hai! Niche se download karein."
    except Exception as e:
        state["msg"] = f"❌ Error: {str(e)}"
    finally:
        state["run"] = False

def start_job(script, lang, fmt, sc_n, brand, engine_mode, user_key):
    if state["run"]:
        return state["msg"], state["vid"]
    k = (user_key or "").strip() or GEMINI_API_KEY
    if not k:
        return "❌ Gemini API Key missing hai!", None
    if not (script or "").strip():
        return "❌ Kripya pehle Topic ya Prompt likhein!", None
    state["run"] = True
    state["msg"] = "🚀 Video generation shuru ho gaya hai (Phone lock kar sakte hain)..."
    threading.Thread(target=worker, args=(script, lang, fmt, sc_n, brand, engine_mode, k), daemon=True).start()
    return state["msg"], state["vid"]

def check_status():
    return state["msg"], state["vid"]

with gr.Blocks(title="AutoClip-AI Studio") as demo:
    gr.Markdown("## 🎬 AutoClip-AI Video Studio (Pro Edition)")
    with gr.Row():
        script_in = gr.Textbox(label="Topic / Prompt", placeholder="Jaise: Gaming PC Assembly step by step...", lines=3)
    with gr.Row():
        engine_in = gr.Dropdown(
            choices=["Real AI Video (Google Veo 3.1 + Auto Fallback)", "Fast Free Mode (Wikipedia HD Motion)"],
            value="Real AI Video (Google Veo 3.1 + Auto Fallback)",
            label="Video Engine"
        )
        sc_in = gr.Slider(minimum=3, maximum=10, value=5, step=1, label="Scenes (5-10)")
    with gr.Row():
        lang_in = gr.Dropdown(choices=["Hindi", "English"], value="Hindi", label="AI Voice Language")
        fmt_in = gr.Dropdown(choices=["16:9 (YouTube Video)", "9:16 (YouTube Shorts)"], value="16:9 (YouTube Video)", label="Format")
        brand_in = gr.Textbox(label="Channel Watermark", value="VINOD PC SOLUTIONS")
    key_in = gr.Textbox(label="Gemini API Key (Optional agar Render me set hai)", type="password")
    with gr.Row():
        btn_gen = gr.Button("🚀 Generate Video", variant="primary")
        btn_chk = gr.Button("🔄 Check / Load Ready Video")
    status_out = gr.Textbox(label="Live Status", value=state["msg"], interactive=False)
