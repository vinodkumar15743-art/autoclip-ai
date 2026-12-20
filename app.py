import os
import json
import uuid
import textwrap
import subprocess
from gtts import gTTS
from PIL import Image, ImageDraw, ImageFont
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

def create_slide_image(title_text, bg_color, w, h, out_img):
    img = Image.new("RGB", (w, h), color=bg_color)
    draw = ImageDraw.Draw(img)
    
    # Border design
    margin = 40
    draw.rectangle([margin, margin, w - margin, h - margin], outline=(255, 200, 50), width=6)
    
    # Text wrap aur center alignment
    font = ImageFont.load_default(size=42 if w < h else 48)
    lines = textwrap.wrap(title_text, width=22 if w < h else 38)
    
    total_h = len(lines) * 60
    y_text = (h - total_h) // 2
    
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        text_w = bbox[2] - bbox[0]
        x_text = (w - text_w) // 2
        draw.text((x_text, y_text), line, fill=(255, 255, 255), font=font)
        y_text += 65
        
    img.save(out_img)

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
        Return ONLY a valid JSON array of 3 objects. Each object must have:
        - "narration": short spoken sentence in {lang_instruction} (10-15 words)
        - "slide_text": short punchy headline in English/Hinglish (4-7 words) to show on screen
        Example: [{{"narration": "...", "slide_text": "..."}}]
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
        lang_code = "hi" if "Hindi" in language else "en"
        w, h = (720, 1280) if "9:16" in video_format else (1280, 720)
        
        colors = [(20, 30, 60), (45, 20, 65), (15, 50, 45)]
        scene_videos = []

        for idx, scene in enumerate(scenes):
            narration = scene["narration"]
            slide_text = scene.get("slide_text", prompt[:30])
            
            audio_path = os.path.join(work_dir, f"audio_{idx}.mp3")
            generate_voice(narration, lang_code, audio_path)
            dur = get_audio_duration(audio_path) + 0.3

            img_path = os.path.join(work_dir, f"img_{idx}.jpg")
            create_slide_image(slide_text, colors[idx % len(colors)], w, h, img_path)

            clip_path = os.path.join(work_dir, f"clip_{idx}.mp4")
            cmd = [
                FFMPEG_EXE, "-y",
                "-loop", "1", "-i", img_path,
                "-i", audio_path,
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

        final_out = f"/tmp/final_ai_video_{job_id}.mp4"
        merge_cmd = [
            FFMPEG_EXE, "-y", "-f", "concat", "-safe", "0",
            "-i", list_file, "-c", "copy", final_out
        ]
        subprocess.run(merge_cmd, check=True)

        return final_out, "✅ Video sirf kuch seconds mein taiyar ho gaya! Niche se download karein."

    except Exception as e:
        return None, f"❌ Error: {str(e)}"

with gr.Blocks(title="AutoVideo AI") as demo:
    gr.Markdown("## 🎬 AutoVideo AI - Super Fast Prompt Se Video Banayein")
    
    api_box = gr.Textbox(
        label="Gemini API Key", 
        type="password", 
        value=GEMINI_API_KEY
    )
    prompt_box = gr.Textbox(
        label="Video Topic / Prompt Likhein", 
        lines=3, 
        placeholder="Jaise: Gaming PC mein NVMe SSD lagane ke 3 fayde..."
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
