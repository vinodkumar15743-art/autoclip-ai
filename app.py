import os, json, uuid, time, textwrap, threading, subprocess, requests
from PIL import Image, ImageDraw, ImageFont, ImageEnhance
from gtts import gTTS
import gradio as gr
import imageio_ffmpeg
from google import genai

FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
LAST_VIDEO = "/tmp/latest_master.mp4"
state = {"run": False, "msg": "ℹ️ Ready! Script dalein aur Submit dabayein.", "vid": LAST_VIDEO if os.path.exists(LAST_VIDEO) else None}

def get_dur(p):
    r = subprocess.run([FFMPEG_EXE, "-i", p], stderr=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    for l in r.stderr.splitlines():
        if "Duration:" in l:
            h, m, s = l.split("Duration:")[1].split(",")[0].strip().split(":")
            return float(h)*3600 + float(m)*60 + float(s)
    return 4.0

def fetch_img(title, out_j):
    hdr = {"User-Agent": "VinodPCStudio/7.0 (vinod@example.com)"}
    api = "https://" + "en.wikipedia.org/w/api.php"
    try:
        for prm in [{"action":"query","titles":title,"prop":"pageimages","pithumbsize":"1280","format":"json"},
                    {"action":"query","generator":"search","gsrsearch":title,"gsrlimit":"3","prop":"pageimages","pithumbsize":"1280","format":"json"}]:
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

def worker(script, lang, fmt, sc_n, brand, key):
    wdir = f"/tmp/yt_{str(uuid.uuid4())[:6]}"
    os.makedirs(wdir, exist_ok=True)
    try:
        state["msg"] = "⏳ 5% - Gemini AI script bana raha hai..."
        client = genai.Client(api_key=key)
        lstr = "Hindi (Devanagari script)" if "Hindi" in lang else "English"
        n = int(sc_n)
        sp = f"Convert this topic/script into {n} scenes: '{script}'. Return ONLY JSON array of {n} objects with keys: narration (12-16 words in {lstr}), caption (5-8 English words), wiki_topic (Wikipedia title like Motherboard, Central processing unit, Random-access memory, Solid-state drive, Graphics processing unit, Power supply unit)."
        raw = client.models.generate_content(model="gemini-3.5-flash-lite", contents=sp).text.strip()
        if "```" in raw:
            raw = raw.split("```")[1].replace("json", "", 1).strip()
        scenes = json.loads(raw)
        w, h = (720, 1280) if "9:16" in fmt else (1280, 720)
        clips = []
        for i, sc in enumerate(scenes):
            state["msg"] = f"⏳ {int(15 + i*(75/n))}% - Scene {i+1}/{n} ban raha hai (Screen band hone par bhi chalta rahega)..."
            aud = f"{wdir}/a_{i}.mp3"
            gTTS(text=sc["narration"], lang="hi" if "Hindi" in lang else "en").save(aud)
            dur = get_dur(aud) + 0.3
            ovp, rj, hdj, sv = f"{wdir}/ov_{i}.png", f"{wdir}/r_{i}.jpg", f"{wdir}/h_{i}.jpg", f"{wdir}/s_{i}.mp4"
            make_ov(sc.get("caption", ""), brand, w, h, ovp)
            if fetch_img(sc.get("wiki_topic", "Motherboard"), rj):
                ImageEnhance.Contrast(Image.open(rj).convert("RGB").resize((w, h))).enhance(1.15).save(hdj)
            else:
                Image.new("RGB", (w, h), (15, 23, 42)).save(hdj)
            vf = f"[0:v]zoompan=z='min(zoom+0.0012,1.12)':d={int(dur*25)}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps=25[bg];[bg][1:v]overlay=0:0[v]"
            subprocess.run([FFMPEG_EXE, "-y", "-loop", "1", "-i", hdj, "-i", ovp, "-i", aud, "-filter_complex", vf, "-map", "[v]", "-map", "2:a", "-t", str(dur), "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-shortest", sv], check=True)
            clips.append(sv)
        state["msg"] = "⏳ 92% - Final Video merge ho raha hai..."
        lf = f"{wdir}/list.txt"
        open(lf, "w").writelines([f"file '{c}'\n" for c in clips])
        subprocess.run([FFMPEG_EXE, "-y", "-f", "concat", "-safe", "0", "-i", lf, "-c", "copy", LAST_VIDEO], check=True)
        state["vid"] = LAST_VIDEO
        state["msg"] = "✅ 100% Complete! Niche se video download karein."
    except Exception as e:
        state["msg"] = f"❌ Error: {str(e)}"
    finally:
        state["run"] = False

def run_job(mode, script, lang, fmt, sc_n, brand, key_in):
    if mode == "Check / Load Ready Video":
        v = LAST_VIDEO if (os.path.exists(LAST_VIDEO) and not state["run"]) else state["vid"]
        return v, v, state["msg"]
    key = key_in.strip() or GEMINI_API_KEY
    if not key or not script.strip():
        return state["vid"], state["vid"], "❌ Script aur Gemini API Key dalein!"
    if not state["run"]:
        state["run"] = True
        state["msg"] = "🚀 Background Job Shuru..."
        threading.Thread(target=worker, args=(script, lang, fmt, sc_n, brand, key), daemon=True).start()
    while state["run"]:
        yield state["vid"], state["vid"], state["msg"]
        time.sleep(2)
    yield state["vid"], state["vid"], state["msg"]

demo = gr.Interface(
    fn=run_job,
    inputs=[
        gr.Radio(["Generate New Video", "Check / Load Ready Video"], value="Generate New Video", label="Action"),
        gr.Textbox(label="Gaming PC Script ya Topic", lines=4),
        gr.Radio(["Hindi", "English"], value="Hindi", label="Language"),
        gr.Radio(["16:9 (YouTube)", "9:16 (Shorts)"], value="16:9 (YouTube)", label="Size"),
        gr.Dropdown(["3", "4", "5", "6"], value="6", label="Scenes"),
        gr.Textbox(label="Channel Watermark", value="VINOD PC SOLUTIONS"),
        gr.Textbox(label="Gemini API Key", type="password", value=GEMINI_API_KEY)
    ],
    outputs=[gr.Video(label="Final Video"), gr.File(label="📥 Direct Download"), gr.Textbox(label="Status")],
    title="🎬 AutoClip AI — Background-Safe YouTube Studio"
)

demo.queue().launch(server_name="0.0.0.0", server_port=int(os.environ.get("PORT", 7860)))
