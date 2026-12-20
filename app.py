import os, json, uuid, asyncio, textwrap, subprocess, requests
from PIL import Image, ImageDraw, ImageFont, ImageEnhance
import edge_tts
import gradio as gr
import imageio_ffmpeg
from google import genai

FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")

async def make_voice(text, voice, out_path):
    await edge_tts.Communicate(text, voice).save(out_path)

def get_dur(path):
    res = subprocess.run([FFMPEG_EXE, "-i", path], stderr=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    for line in res.stderr.splitlines():
        if "Duration:" in line:
            h, m, s = line.split("Duration:")[1].split(",")[0].strip().split(":")
            return float(h)*3600 + float(m)*60 + float(s)
    return 4.0

def fetch_wiki_hd_image(topic_title, out_jpg):
    headers = {"User-Agent": "VinodPCStudio/5.0 (vinod@example.com)"}
    wiki_api = "https://" + "en.wikipedia.org/w/api.php"
    try:
        # Step 1: Exact Wikipedia page image check karein
        params = {
            "action": "query",
            "titles": topic_title,
            "prop": "pageimages",
            "pithumbsize": "1280",
            "format": "json"
        }
        r = requests.get(wiki_api, params=params, headers=headers, timeout=10).json()
        for p in r.get("query", {}).get("pages", {}).values():
            u = p.get("thumbnail", {}).get("source", "")
            if u:
                with open(out_jpg, "wb") as f:
                    f.write(requests.get(u, headers=headers, timeout=12).content)
                return True

        # Step 2: Agar exact title na mile toh search karke image nikalen
        s_params = {
            "action": "query",
            "generator": "search",
            "gsrsearch": topic_title,
            "gsrlimit": "3",
            "prop": "pageimages",
            "pithumbsize": "1280",
            "format": "json"
        }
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

def build_youtube_video(script_prompt, lang, fmt, scenes_count, brand_name, api_key_in, progress=gr.Progress()):
    key = api_key_in.strip() or GEMINI_API_KEY
    if not key or not script_prompt.strip():
        return None, "❌ Topic/Script aur Gemini API Key dalein!"

    progress(0.05, desc="5% - Gemini AI se scene-by-scene script ban rahi hai...")
    jid = str(uuid.uuid4())[:6]
    wdir = f"/tmp/yt_{jid}"
    os.makedirs(wdir, exist_ok=True)

    try:
        client = genai.Client(api_key=key)
        lstr = "Hindi (Devanagari script)" if "Hindi" in lang else "English"
        n = int(scenes_count)
        sys_p = f"""You are a YouTube Tech Video Director. Convert this topic/script into {n} engaging scenes: '{script_prompt}'.
Return ONLY a valid JSON array of {n} objects. Each object MUST have:
- "narration": energetic YouTuber voiceover in {lstr} (12-16 words)
- "caption": short punchy English/Hinglish on-screen subtitle (5-8 words)
- "wiki_topic": exact English Wikipedia article title for real hardware photo (use titles like "Motherboard", "Central processing unit", "Random-access memory", "Solid-state drive", "Graphics processing unit", "Power supply unit", "Computer cooling", "Gaming computer")"""

        res = client.models.generate_content(model="gemini-3.5-flash-lite", contents=sys_p)
        raw = res.text.strip()
        if "```" in raw:
            raw = raw.split("```")[1].replace("json", "", 1).strip()
        scenes = json.loads(raw)

        w, h = (720, 1280) if "9:16" in fmt else (1280, 720)
        voice = "hi-IN-MadhurNeural" if "Hindi" in lang else "en-US-ChristopherNeural"
        clips = []

        for i, sc in enumerate(scenes):
            pct = 0.15 + (i * (0.75 / n))
            progress(pct, desc=f"{int(pct*100)}% - Scene {i+1}/{n} (Real Hardware Photo + Voice + Zoom)...")

            aud = os.path.join(wdir, f"a_{i}.mp3")
            asyncio.run(make_voice(sc["narration"], voice, aud))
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

        progress(0.92, desc="92% - Final YouTube Video merge ho raha hai...")
        lf = os.path.join(wdir, "list.txt")
        with open(lf, "w") as f:
            f.writelines([f"file '{c}'\n" for c in clips])

        final_out = f"/tmp/vinod_pc_final_{jid}.mp4"
        subprocess.run([FFMPEG_EXE, "-y", "-f", "concat", "-safe", "0", "-i", lf, "-c", "copy", final_out], check=True)
        progress(1.0, desc="100% - Complete!")
        return final_out, "✅ 100% Complete! Aapka Pro YouTube Video taiyar hai."
    except Exception as e:
        return None, f"❌ Error: {str(e)}"

demo = gr.Interface(
    fn=build_youtube_video,
    inputs=[
        gr.Textbox(label="Video Topic ya Gaming PC Script Paste Karein", lines=4, placeholder="Gaming PC Assembly Guide..."),
        gr.Radio(["Hindi", "English"], value="Hindi", label="Voice Language"),
        gr.Radio(["16:9 (YouTube)", "9:16 (Shorts)"], value="16:9 (YouTube)", label="Video Size"),
        gr.Dropdown(["3", "4", "5", "6"], value="5", label="Total Scenes"),
        gr.Textbox(label="Channel Name / Watermark", value="VINOD PC SOLUTIONS"),
        gr.Textbox(label="Gemini API Key", type="password", value=GEMINI_API_KEY)
    ],
    outputs=[gr.Video(label="Final YouTube Video"), gr.Textbox(label="Status")],
    title="🎬 AutoClip AI — Pro YouTube Hardware Video Studio"
)

demo.queue(default_concurrency_limit=1).launch(server_name="0.0.0.0", server_port=int(os.environ.get("PORT", 7860)))
