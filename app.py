import os
import shutil
import subprocess
import gradio as gr
import imageio_ffmpeg

FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()
SAVED_MERGED = "latest_merged.mp4"
SAVED_CLIPS = ["latest_clip_1.mp4", "latest_clip_2.mp4", "latest_clip_3.mp4", "latest_clip_4.mp4"]

def load_last_work():
    if os.path.exists(SAVED_MERGED):
        return SAVED_MERGED, None, None, None, "🔄 Pichhla merged video wapas load ho gaya!"
    
    existing = [f if os.path.exists(f) else None for f in SAVED_CLIPS]
    if any(existing):
        return existing[0], existing[1], existing[2], existing[3], "🔄 Pichhle clips wapas load ho gaye!"
    
    return None, None, None, None, "ℹ️ Abhi koi purana video save nahi hai."

def process_videos(v1, v2, v3, v4, mode, video_format):
    video_files = [v for v in [v1, v2, v3, v4] if v is not None]
    if not video_files:
        return None, None, None, None, "❌ Please upload at least one video!"

    # Purani saved files saaf karein
    if os.path.exists(SAVED_MERGED):
        os.remove(SAVED_MERGED)
    for f in SAVED_CLIPS:
        if os.path.exists(f):
            os.remove(f)

    temp_clips = []

    try:
        for i, v_path in enumerate(video_files):
            clip_out = f"temp_{i}.mp4"
            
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

        if mode == "Merge All Clips":
            list_file = "list.txt"
            with open(list_file, "w") as f:
                for clip in temp_clips:
                    f.write(f"file '{os.path.abspath(clip)}'\n")

            merge_cmd = [
                FFMPEG_EXE, "-y", "-f", "concat", "-safe", "0",
                "-i", list_file, "-c", "copy", SAVED_MERGED
            ]
            subprocess.run(merge_cmd, check=True)
            
            os.remove(list_file)
            for clip in temp_clips:
                if os.path.exists(clip):
                    os.remove(clip)

            return SAVED_MERGED, None, None, None, "✅ Video successfully merged & saved!"

        else:
            output_paths = []
            for i, clip in enumerate(temp_clips):
                shutil.move(clip, SAVED_CLIPS[i])
                output_paths.append(SAVED_CLIPS[i])
            while len(output_paths) < 4:
                output_paths.append(None)
            return output_paths[0], output_paths[1], output_paths[2], output_paths[3], "✅ Clips ready & saved!"

    except Exception as e:
        return None, None, None, None, f"❌ Error: {str(e)}"

with gr.Blocks(title="AutoClip AI") as demo:
    gr.Markdown("## 🎬 AutoClip AI - Fast & Free Video Clipper")
    
    with gr.Row():
        v1 = gr.Video(label="Video 1")
        v2 = gr.Video(label="Video 2")
        v3 = gr.Video(label="Video 3")
        v4 = gr.Video(label="Video 4")
        
    with gr.Row():
        mode = gr.Radio(["Merge All Clips", "Separate Clips"], value="Merge All Clips", label="Output Mode")
        video_format = gr.Radio(["16:9 (YouTube)", "9:16 (Shorts)"], value="9:16 (Shorts)", label="Aspect Ratio")
        
    with gr.Row():
        btn = gr.Button("🚀 Generate Clips", variant="primary")
        recover_btn = gr.Button("🔄 Reload Last Video")
        
    status = gr.Textbox(label="Status")
    
    with gr.Row():
        out1 = gr.Video(label="Output 1")
        out2 = gr.Video(label="Output 2")
        out3 = gr.Video(label="Output 3")
        out4 = gr.Video(label="Output 4")
        
    btn.click(
        fn=process_videos,
        inputs=[v1, v2, v3, v4, mode, video_format],
        outputs=[out1, out2, out3, out4, status]
    )
    
    recover_btn.click(
        fn=load_last_work,
        inputs=None,
        outputs=[out1, out2, out3, out4, status]
    )
    
    # App reload hote hi automatically pichhla video dikhane ke liye
    demo.load(
        fn=load_last_work,
        inputs=None,
        outputs=[out1, out2, out3, out4, status]
    )

port = int(os.environ.get("PORT", 7860))
demo.queue(default_concurrency_limit=1).launch(server_name="0.0.0.0", server_port=port)
