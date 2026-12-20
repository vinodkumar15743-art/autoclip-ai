import os
import uuid
import subprocess
import gradio as gr

def get_video_duration(input_path):
    cmd = [
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", input_path
    ]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        return float(result.stdout)
    except:
        return 10.0

def process_videos(v1, v2, v3, v4, mode, video_format):
    video_files = [v for v in [v1, v2, v3, v4] if v is not None]
    if not video_files:
        return None, None, None, None, "❌ Please upload at least one video!"

    job_id = str(uuid.uuid4())[:6]
    temp_clips = []
    output_paths = []

    try:
        for i, v_path in enumerate(video_files):
            dur = min(10.0, get_video_duration(v_path))
            clip_out = f"temp_{job_id}_{i}.mp4"
            
            # Aspect Ratio aur Resolution set karein (Low RAM ke liye 480p)
            if video_format == "9:16 (Shorts)":
                vf_filter = "scale=-2:480,crop=270:480"
            else:
                vf_filter = "scale=-2:480"

            cmd = [
                "ffmpeg", "-y", "-i", v_path,
                "-t", str(dur),
                "-vf", vf_filter,
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28",
                "-c:a", "aac", "-b:a", "96k",
                clip_out
            ]
            subprocess.run(cmd, check=True)
            temp_clips.append(clip_out)

        if mode == "Merge All Clips":
            list_file = f"list_{job_id}.txt"
            with open(list_file, "w") as f:
                for clip in temp_clips:
                    f.write(f"file '{os.path.abspath(clip)}'\n")

            merged_out = f"merged_{job_id}.mp4"
            merge_cmd = [
                "ffmpeg", "-y", "-f", "concat", "-safe", "0",
                "-i", list_file, "-c", "copy", merged_out
            ]
            subprocess.run(merge_cmd, check=True)
            
            # Temporary files delete karein
            os.remove(list_file)
            for clip in temp_clips:
                if os.path.exists(clip):
                    os.remove(clip)

            return merged_out, None, None, None, "✅ Video successfully merged (Low RAM Mode)!"

        else:
            output_paths = list(temp_clips)
            while len(output_paths) < 4:
                output_paths.append(None)
            return output_paths[0], output_paths[1], output_paths[2], output_paths[3], "✅ Clips ready!"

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
        
    btn = gr.Button("🚀 Generate Clips", variant="primary")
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

port = int(os.environ.get("PORT", 7860))
demo.queue(default_concurrency_limit=1).launch(server_name="0.0.0.0", server_port=port)
