import os, json, uuid, subprocess
from gtts import gTTS
import gradio as gr
import imageio_ffmpeg
from google import genai
from huggingface_hub import InferenceClient

FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
HF_TOKEN = os.environ.get("HF_TOKEN", "")

def get_audio_dur(path):
    res = subprocess.run([FFMPEG_EXE, "-i", path], stderr=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    for line in res.stderr.splitlines():
        if "Duration:" in line:
            h, m, s = line.split("Duration:")[1].split(",")[0].strip().split(":")
            return float(h)*3600 + float(m)*60 + float(s)
    return 4.0

def generate_real_clip(video_prompt, hf_token, out_path):
def generate_real_clip(video_prompt, hf_token, out_path):
    client = InferenceClient(provider="auto", api_key=hf_token)
    models = ["Wan-AI/Wan2.2-TI2V-5B", "Wan-AI/Wan2.1-T2V-1.3B", "tencent/HunyuanVideo-1.5"]
    last_err = None
    for m in models:
        try:
            video_bytes = client.text_to_video(video_prompt, model=m)
            with open(out_path, "wb") as f:
                f.write(video_bytes)
            if os.path.exists(out_path) and os.path.getsize(out_path) > 1000:
                return True
        except Exception as e:
            last_err = e
            continue
    raise Exception(f"Provider/Credit issue: {last_err}")


def create_real_ai_video(prompt, lang, fmt, gemini_key_in, hf_token_in):
    g_key = gemini_key_in.strip() or GEMINI_API_KEY
    h_tok = hf_token_in.strip() or HF_TOKEN
    if not g_key or not h_tok:
        return None, "❌ Gemini API Key aur Hugging Face Token (hf_...) dono dalein!"
    if not prompt.strip():
        return None, "❌ Video ka topic ya prompt likhein!"

    jid = str(uuid.uuid4())[:6]
    wdir = f"/tmp/real_{jid}"
    os.makedirs(wdir, exist_ok=True)

    try:
        g_client = genai.Client(api_key=g_key)
        lstr = "Hindi (Devanagari script)" if "Hindi" in lang else "English"
        sys_p = f"""Break this video idea into 3 short visual scenes: '{prompt}'.
Return ONLY valid JSON array of 3 objects with keys:
- "narration": short spoken line in {lstr} (8-12 words)
- "video_prompt": detailed realistic 4k camera shot description in English (e.g., 'Close up of technician hands installing CPU on gaming motherboard, RGB lighting, cinematic')"""

        res = g_client.models.generate_content(model="gemini-3.5-flash-lite", contents=sys_p)
        raw = res.text.strip()
        if "```" in raw:
            raw = raw.split("```")[1].replace("json", "", 1).strip()
        scenes = json.loads(raw)

        scale_f = "scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280" if "9:16" in fmt else "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720"
        final_clips = []

        for i, sc in enumerate(scenes):
            aud = os.path.join(wdir, f"a_{i}.mp3")
            gTTS(text=sc["narration"], lang="hi" if "Hindi" in lang else "en").save(aud)
            dur = get_audio_dur(aud) + 0.2

            raw_vid = os.path.join(wdir, f"raw_{i}.mp4")
            generate_real_clip(sc["video_prompt"], h_tok, raw_vid)

            synced_vid = os.path.join(wdir, f"sync_{i}.mp4")
            cmd = [
                FFMPEG_EXE, "-y", "-stream_loop", "-1", "-i", raw_vid, "-i", aud,
                "-vf", scale_f, "-t", str(dur), "-c:v", "libx264", "-preset", "ultrafast",
                "-c:a", "aac", "-b:a", "128k", "-shortest", synced_vid
            ]
            subprocess.run(cmd, check=True)
            final_clips.append(synced_vid)

        lf = os.path.join(wdir, "list.txt")
        with open(lf, "w") as f:
            f.writelines([f"file '{c}'\n" for c in final_clips])

        out_file = f"/tmp/real_assembly_{jid}.mp4"
        subprocess.run([FFMPEG_EXE, "-y", "-f", "concat", "-safe", "0", "-i", lf, "-c", "copy", out_file], check=True)
        return out_file, "✅ Real AI Video taiyar hai! Niche se download karein."
    except Exception as e:
        return None, f"❌ Error: {str(e)}"

demo = gr.Interface(
    fn=create_real_ai_video,
    inputs=[
        gr.Textbox(label="Video Topic / Prompt", lines=3, placeholder="e.g. Technician assembling a gaming PC with RGB lights..."),
        gr.Radio(["Hindi", "English"], value="Hindi", label="Voice Language"),
        gr.Radio(["9:16 (Shorts)", "16:9 (YouTube)"], value="9:16 (Shorts)", label="Video Size"),
        gr.Textbox(label="Gemini API Key", type="password", value=GEMINI_API_KEY),
        gr.Textbox(label="Hugging Face Token (hf_...)", type="password", value=HF_TOKEN)
    ],
    outputs=[gr.Video(label="Real AI Generated Video"), gr.Textbox(label="Status")],
    title="🎬 AutoClip AI — Real Text-to-Video Generator"
)

demo.queue(default_concurrency_limit=1).launch(server_name="0.0.0.0", server_port=int(os.environ.get("PORT", 7860)))
