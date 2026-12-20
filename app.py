import os
import json
import uuid
import asyncio
import urllib.parse
import subprocess
import requests
import edge_tts
import gradio as gr
import imageio_ffmpeg
from google import genai

FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")

async def generate_voice(text, voice, out_audio):
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(out_audio)

def get_audio_duration(audio_path):
    cmd = [FFMPEG_EXE, "-i", audio_path]
    res = subprocess.run(cmd, stderr=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    for line in res.stderr.splitlines():
        if "Duration:" in line:
            t = line.split("Duration:")[1].split(",")[0].strip()
            h, m, s = t.split(":")
            return float(h)*3600 + float(m)*60 + float(s)
    return 4.0

def create_video_from_prompt(prompt, language, video_format, api_key_input):
    api_key = api_key_input.strip() if api_key_input.strip() else GEMINI_API_KEY
    if not api_key:
        return None, "❌ Kripya apni Gemini API Key dalein!"
    if not prompt.strip():
        return None, "❌ Kripya video ka topic ya prompt likhein!"

    job_id = str(uuid.uuid4())[:6]
    work_dir = f"/tmp/vid_{job_id}"
    os.makedirs(work_dir, exist_ok=True)

    try:
        client = genai.Client(api_key=api_key)
        lang_instruction = "Hindi (Devanagari script)" if "Hindi" in language else "English"
        
        sys_prompt = f"""
        Create a short 3-scene YouTube video script on the topic: '{prompt}'.
        Write the narration in {lang_instruction}.
        Return ONLY valid JSON array of 3 objects. Each object must have:
        - "narration": short spoken sentence (10-15 words)
        - "image_prompt": detailed English visual description for AI image generator
        Example: [{{"narration": "...", "image_prompt": "..."}}]
        """
        
        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=sys_prompt,
        )
        
        raw_text = response.text.strip()
        if "```json" in raw_text:
            raw_text = raw_text.split("```json")[1].split("```")[0].strip()
        elif "```" in raw_text:
            raw_text = raw_text.split("```")[1].split("```")[0].strip()
            
        scenes = json.loads(raw_text)
        voice = "hi-IN-MadhurNeural" if "Hindi" in language else "en-US-ChristopherNeural"
        
        w, h = (720, 1280) if "9:16" in video_format else (1280, 720)
        scene_videos = []

        for idx, scene in enumerate(scenes):
            narration = scene["narration"]
            img_prompt = urllib.parse.quote(scene["image_prompt"] + ", cinematic, 4k, high quality")
            
            audio_path = os.path.join(work_dir, f"audio_{idx}.mp3")
            asyncio.run(generate_voice(narration, voice, audio_path))
            dur = get_audio_duration(audio_path) + 0.4

            img_url = f"https://pollinations.ai{img_prompt}?width={w}&height={h}&nologo=true"
            img_path = os.path.join(work_dir, f"img_{idx}.jpg")
            img_data = requests.get(img_url, timeout=30).content
            with open(img_path, "wb") as f:
                f.write(img_data)

            clip_path = os.path.join(work_dir, f"clip_{idx}.mp4")
            cmd = [
                FFMPEG_EXE, "-y",
                "-loop", "1", "-i", img_path,
                "-i", audio_path,
                "-c:v", "libx264", "-t", str(dur),
                "-pix_fmt", "yuv420p", "-vf", f"scale={w}:{h}",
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

        final_out = f"/tmp/final_ai_video_{job_id}.mp4"
        merge_cmd = [
            FFMPEG_EXE, "-y", "-f", "concat", "-safe", "0",
            "-i", list_file, "-c", "copy", final_out
        ]
        subprocess.run(merge_cmd, check=True)

        return final_out, "✅ Aapka AI Video taiyar hai! Niche se download karein."

    except Exception as e:
        return None, f"❌ Error: {str(e)}"

with gr.Blocks(title="AutoVideo AI") as demo:
    gr.Markdown("## 🎬 AutoVideo AI - Prompt Se Video Banayein")
    
    api_box = gr.Textbox(
        label="Gemini API Key (Ek baar dalein)", 
        type="password", 
        value=GEMINI_API_KEY,
        placeholder="AIzaSy... ya AQ.Ab8..."
    )
    prompt_box = gr.Textbox(
        label="Video Topic / Prompt Likhein", 
        lines=3, 
        placeholder="Jaise: Success ke 3 sabse bade niyam, ya Gaming PC build kaise karein..."
    )
    
    with gr.Row():
        lang = gr.Radio(["Hindi", "English"], value="Hindi", label="Voice Language")
        fmt = gr.Radio(["9:16 (Shorts)", "16:9 (YouTube)"], value="9:16 (Shorts)", label="Video Size")
        
    btn = gr.Button("✨ Generate AI Video", variant="primary")
    status = gr.Textbox(label="Status")
    out_vid = gr.Video(label="Generated AI Video")
    
    btn.click(
        fn=create_video_from_prompt,
        inputs=[prompt_box, lang, fmt, api_box],
        outputs=[out_vid, status]
    )

port = int(os.environ.get("PORT", 7860))
demo.queue(default_concurrency_limit=1).launch(server_name="0.0.0.0", server_port=port)
