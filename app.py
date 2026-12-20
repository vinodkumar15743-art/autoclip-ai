import os
import shutil
import subprocess
import gradio as gr
import imageio_ffmpeg

FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()
OUTPUT_DIR = "/tmp/autoclip_saved"
os.makedirs(OUTPUT_DIR, exist_ok=True)
SAVED_MERGED = os.path.join(OUTPUT_DIR, "latest_merged.mp4")

def load_last_work():
    if os.path.exists(SAVED_MERGED) and os.path.getsize(SAVED_MERGED) > 0:
        return SAVED_MERGED, SAVED_MERGED, "✅ Pichhla video recover ho gaya! Niche se download karein."
    return None, None, "ℹ️ Koi purana video nahi mila (Naya video generate karein)."

def process_videos(v1, v2, v3, v4, mode, video_format):
    video_files = [v for v in [v1, v2, v3, v4] if v is not None]
    if not video_files:
        return None, None, "❌ Kam se kam ek video upload karein!"

    if os.path.exists(SAVED_MERGED):
        os.remove(SAVED_MERGED)

    temp_clips = []

    try:
        for i, v_path in enumerate(video_files):
            clip_out = os.path.join(OUTPUT_DIR, f"temp_{i}.mp4")
            
            if video_format == "9:16 (Shorts)":
                vf_filter = "scale=-2:480,crop=270:480"
            else:
                vf_filter = "scale=-2:480"

            cmd = [
                FFMPEG_EXE, "-y", "-i", v_path,
                "-t", "10",
                "-vf", vf_filter,
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28",
                "-c:a", "aac", "-b:a", "96k",
                clip_out
            ]
            subprocess.run(cmd, check=True)
            temp_clips.append(clip_out)

        list_file = os.path.join(OUTPUT_DIR, "list.txt")
        with open(list_file, "w") as f:
            for clip in temp_clips:
                f.write(f"file '{clip}'\n")

        merge_cmd = [
            FFMPEG_EXE, "-y", "-f", "concat", "-safe", "0",
            "-i", list_file, "-c", "copy", SAVED_MERGED
        ]
        subprocess.run(merge_cmd, check=True)
        
        os.remove(list_file)
        for clip in temp_clips:
            if os.path.exists(clip):
                os.remove(clip)

        return SAVED_MERGED, SAVED_MERGED, "✅ Video taiyar hai! Reload karne par bhi yahi rahega."

    except Exception as e:
        return None, None, f"❌ Error: {str(e)}"

with gr.Blocks(title="AutoClip AI") as demo:
    gr.Markdown("## 🎬 AutoClip AI - Fast & Free Video Clipper")
    
    with gr.Row():
        v1 = gr.Video(label="Video 1")
        v2 = gr.Video(label="Video 2")
        v3 = gr.Video(label="Video 3")
        v4 = gr.Video(label="Video 4")
        
    with gr.Row():
        mode = gr.Radio(["Merge All Clips"], value="Merge All Clips", label="Output Mode")
        video_format = gr.Radio(["16:9 (YouTube)", "9:16 (Shorts)"], value="9:16 (Shorts)", label="Aspect Ratio")
        
    with gr.Row():
        btn = gr.Button("🚀 Generate Clips", variant="primary")
        recover_btn = gr.Button("🔄 Reload Last Video")
        
    status = gr.Textbox(label="Status")
    
    with gr.Row():
        out_video = gr.Video(label="Video Preview")
        out_file = gr.File(label="📥 Direct Download File (Click to Save)")
        
    btn.click(
        fn=process_videos,
        inputs=[v1, v2, v3, v4, mode, video_format],
        outputs=[out_video, out_file, status]
    )
    
    recover_btn.click(
        fn=load_last_work,
        inputs=None,
        outputs=[out_video, out_file, status]
    )
    
    demo.load(
        fn=load_last_work,
        inputs=None,
        outputs=[out_video, out_file, status]
    )

port = int(os.environ.get("PORT", 7860))
demo.queue(default_concurrency_limit=1).launch(server_name="0.0.0.0", server_port=port)
