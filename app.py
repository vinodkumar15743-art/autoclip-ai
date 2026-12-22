import os, json, uuid, time, textwrap, threading, subprocess, requests
from PIL import Image, ImageDraw, ImageFont, ImageEnhance
from gtts import gTTS
import gradio as gr
import imageio_ffmpeg
from google import genai

FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()
ENV_GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
ENV_PIXABAY_KEY = (os.environ.get("PIXABAY_API_KEY", "") or "59305070-5040567f721cf9534e7d5b257").strip()
RENDER_URL = os.environ.get("RENDER_EXTERNAL_URL", "")
LAST_VIDEO = "/tmp/latest_master.mp4"
state = {"run": False, "msg": "ℹ️ Ready! Topic likhein aur Generate Video dabayein.", "vid": LAST_VIDEO if os.path.exists(LAST_VIDEO) else None}

def keep_alive():
    port = os.environ.get("PORT", "7860")
    while True:
        time.sleep(30)
        if state["run"]:
            try:
                if RENDER_URL: requests.get(RENDER_URL, timeout=5)
                requests.get(f"http://127.0.0.1:{port}", timeout=5)
            except: pass

threading.Thread(target=keep_alive, daemon=True).start()

def get_dur(p):
    r = subprocess.run([FFMPEG_EXE, "-i", p], stderr=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    for l in r.stderr.splitlines():
        if "Duration:" in l:
            h, m, s = l.split("Duration:")[1].split(",")[0].strip().split(":")
            return float(h)*3600 + float(m)*60 + float(s)
    return 4.0

def ask_gemini(client, prompt):
    err = None
    for m in ["gemini-3.5-flash-lite", "gemini-2.5-flash", "gemini-3.5-flash"]:
        for _ in range(2):
            try: return client.models.generate_content(model=m, contents=prompt).text.strip()
            except Exception as e:
                err = e
                time.sleep(2)
    raise err

def fetch_vid(q, pk, out_mp4):
    if not pk: return False
    try:
        r = requests.get("https://pixabay.com" + "/api/videos/", params={"key": pk, "q": q, "per_page": 5}, timeout=12).json()
        for hit in r.get("hits", []):
            v = hit.get("videos", {})
            u = v.get("medium", {}).get("url") or v.get("small", {}).get("url")
            if u:
                d = requests.get(u, timeout=20).content
                if len(d) > 50000:
                    open(out_mp4, "wb").write(d)
                    return True
    except: pass
    return False

def fetch_img(title, out_j):
    hdr = {"User-Agent": "VinodPCStudio/18.0 (vinod@example.com)"}
    api = "https://wikipedia.org" + "/w/api.php"
    try:
        for prm in [{"action": "query", "titles": title, "prop": "pageimages", "pithumbsize": "1280", "format": "json"}, {"action": "query", "generator": "search", "gsrsearch": title, "gsrlimit": "3", "prop": "pageimages", "pithumbsize": "1280", "format": "json"}]:
            r = requests.get(api, params=prm, headers=hdr, timeout=10).json()
            for p in r.get("query", {}).get("pages", {}).values():
                u = p.get("thumbnail", {}).get("source", "")
                if u:
                    open(out_j, "wb").write(requests.get(u, headers=hdr, timeout=12).content)
                    return True
    except: pass
    return False

def make_ov(cap, brand, w, h, out_p):
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    fb, fc = ImageFont.load_default(size=26), ImageFont.load_default(size=36 if w < h else 40)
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

def worker(script, lang, fmt, sc_n, brand, mode, gk, pk):
    wdir = f"/tmp/yt_{str(uuid.uuid4())[:6]}"
    os.makedirs(wdir, exist_ok=True)
    try:
        state["msg"] = "⏳ 5% - Gemini AI scenes bana raha hai..."
        client = genai.Client(api_key=gk)
        lstr = "Hindi (Devanagari script)" if "Hindi" in lang else "English"
        n = int(sc_n)
        sp = f"Break this topic into {n} video scenes: '{script}'. Return ONLY JSON array of {n} objects with keys: narration (12-16 words in {lstr}), caption (5-8 English words), search_query (1-2 English words like 'computer', 'gaming', 'technology'), wiki_topic (English Wikipedia title)."
        raw = ask_gemini(client, sp)
        fn = chr(96) * 3
        if fn in raw: raw = raw.split(fn)[1].replace("json", "", 1).strip()
        scenes = json.loads(raw)
        w, h = (720, 1280) if "9:16" in fmt else (1280, 720)
        clips = []
        for i, sc in enumerate(scenes):
            pct = int(12 + i * (78 / n))
            aud = f"{wdir}/a_{i}.mp3"
            gTTS(text=sc["narration"], lang="hi" if "Hindi" in lang else "en").save(aud)
            dur = get_dur(aud) + 0.3
            ovp, sv, rmp4 = f"{wdir}/ov_{i}.png", f"{wdir}/s_{i}.mp4", f"{wdir}/raw_{i}.mp4"
            make_ov(sc.get("caption", ""), brand, w, h, ovp)
            got = False
            if "Pixabay" in mode:
                state["msg"] = f"⏳ {pct}% - Scene {i+1}/{n}: Real HD Video download ho rahi hai..."
                got = fetch_vid(sc.get("search_query", "technology"), pk, rmp4)
            if got:
                vf = f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps=25[bg];[bg][1:v]overlay=0:0[v]"
                subprocess.run([FFMPEG_EXE, "-y", "-stream_loop", "-1", "-i", rmp4, "-i", ovp, "-i", aud, "-filter_complex", vf, "-map", "[v]", "-map", "2:a", "-t", str(dur), "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-shortest", sv], check=True)
            else:
                state["msg"] = f"⏳ {pct}% - Scene {i+1}/{n}: HD Motion render ho raha hai..."
                rj, hdj = f"{wdir}/r_{i}.jpg", f"{wdir}/h_{i}.jpg"
                if fetch_img(sc.get("wiki_topic", "Motherboard"), rj): ImageEnhance.Contrast(Image.open(rj).convert("RGB").resize((w, h))).enhance(1.15).save(hdj)
                else: Image.new("RGB", (w, h), (15, 23, 42)).save(hdj)
                vf = f"[0:v]zoompan=z='min(zoom+0.0012,1.12)':d={int(dur*25)}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps=25[bg];[bg][1:v]overlay=0:0[v]"
                subprocess.run([FFMPEG_EXE, "-y", "-loop", "1", "-i", hdj, "-i", ovp, "-i", aud, "-filter_complex", vf, "-map", "[v]", "-map", "2:a", "-t", str(dur), "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-shortest", sv], check=True)
            clips.append(sv)
        state["msg"] = "⏳ 94% - Final MP4 export ho rahi hai..."
        lf = f"{wdir}/list.txt"
        open(lf, "w").writelines([f"file '{c}'\n" for c in clips])
        subprocess.run([FFMPEG_EXE, "-y", "-f", "concat", "-safe", "0", "-i", lf, "-c", "copy", LAST_VIDEO], check=True)
        state["vid"] = LAST_VIDEO
        state["msg"] = "✅ Real Video taiyar hai! Niche se download karein."
    except Exception as e: state["msg"] = f"❌ Error: {str(e)}"
    finally: state["run"] = False

def start_job(script, lang, fmt, sc_n, brand, mode, ugk, upk):
    if state["run"]: return state["msg"], state["vid"]
    gk, pk = (ugk or "").strip() or ENV_GEMINI_KEY, (upk or "").strip() or ENV_PIXABAY_KEY
    if not gk: return "❌ Gemini API Key dalein!", None
    if not (script or "").strip(): return "❌ Topic likhein!", None
    state["run"] = True
    state["msg"] = "🚀 Real Video generation shuru ho gaya hai..."
    threading.Thread(target=worker, args=(script, lang, fmt, sc_n, brand, mode, gk, pk), daemon=True).start()
    return state["msg"], state["vid"]

with gr.Blocks(title="AutoClip-AI Studio") as demo:
    gr.Markdown("## 🎬 AutoClip-AI Video Studio (Pro Real-Video)")
    script_in = gr.Textbox(label="Topic / Prompt", placeholder="Jaise: Gaming PC Assembly step by step...", lines=3)
    with gr.Row():
        engine_in = gr.Dropdown(choices=["Real HD Videos (Pixabay Auto)", "Photo Motion Only"], value="Real HD Videos (Pixabay Auto)", label="Video Engine")
        sc_in = gr.Slider(minimum=3, maximum=10, value=5, step=1, label="Scenes (5-10)")
    with gr.Row():
        lang_in = gr.Dropdown(choices=["Hindi", "English"], value="Hindi", label="AI Voice Language")
        fmt_in = gr.Dropdown(choices=["16:9 (YouTube Video)", "9:16 (YouTube Shorts)"], value="16:9 (YouTube Video)", label="Format")
        brand_in = gr.Textbox(label="Channel Watermark", value="VINOD PC SOLUTIONS")
    with gr.Row():
        gkey_in = gr.Textbox(label="Gemini API Key", value=ENV_GEMINI_KEY, placeholder="Apni Gemini Key yahan paste karein", type="password")
        pkey_in = gr.Textbox(label="Pixabay API Key (Auto-Saved)", value=ENV_PIXABAY_KEY, type="password")
    with gr.Row():
        btn_gen = gr.Button("🚀 Generate Video", variant="primary")
        btn_chk = gr.Button("🔄 Check / Load Ready Video")
    status_out = gr.Textbox(label="Live Status", value=state["msg"], interactive=False)
    vid_out = gr.Video(label="Final MP4 Output", value=state["vid"])
    btn_gen.click(start_job, [script_in, lang_in, fmt_in, sc_in, brand_in, engine_in, gkey_in, pkey_in], [status_out, vid_out])
    btn_chk.click(lambda: (state["msg"], state["vid"]), None, [status_out, vid_out])

demo.launch(server_name="0.0.0.0", server_port=int(os.environ.get("PORT", 7860)))
