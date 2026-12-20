import os
import gc
import PIL.Image
if not hasattr(PIL.Image, 'ANTIALIAS'):
    PIL.Image.ANTIALIAS = PIL.Image.LANCZOS

import gradio as gr
from moviepy.editor import VideoFileClip, concatenate_videoclips

def process_videos(v1, v2, v3, v4, mode, video_format):
    video_files = [v for v in [v1, v2, v3, v4] if v is not None]
    
    if not video_files:
        return None, None, None, None, "❌ Please upload at least one video!"
    
    loaded_videos = []
    final_clips = []
    output_paths = []
    
    try:
        # Size (16:9 ya 9:16 Shorts) set karne ka function
        def format_clip(clip):
            if clip.h > 480:
                clip = clip.resize(height=480)
            if video_format == "9:16 (Shorts)":
                w, h = clip.size
                target_w = int(h * 9 / 16)
                if w > target_w:
                    clip = clip.crop(x_center=w/2, width=target_w)
            return clip

        # Videos load aur cut karein
        for idx, file_path in enumerate(video_files):
            vid = VideoFileClip(file_path)
            loaded_videos.append(vid)
            
            # Har video se shuruat ke 10 second ka clip nikalein (Aap apna custom logic yahan rakh sakte hain)
            duration = min(10, vid.duration)
            sub = vid.subclip(0, duration)
            sub = format_clip(sub)
            final_clips.append(sub)

        if mode == "Merge All Clips":
            final_video = concatenate_videoclips(final_clips, method="compose")
            out_name = "merged_output.mp4"
            final_video.write_videofile(out_name, codec="libx264", audio_codec="aac", fps=24, preset="ultrafast")
            final_video.close()
            return out_name, None, None, None, "✅ Video successfully merged!"
        
        else:  # Separate Clips
            for i, c in enumerate(final_clips):
                out_name = f"clip_{i+1}.mp4"
                c.write_videofile(out_name, codec="libx264", audio_codec="aac", fps=24, preset="ultrafast")
                output_paths.append(out_name)
                c.close()
            
            # 4 outputs pure karne ke liye None pad karein
            while len(output_paths) < 4:
                output_paths.append(None)
                
            return output_paths[0], output_paths[1], output_paths[2], output_paths[3], "✅ Clips created successfully!"

    except Exception as e:
        return None, None, None, None, f"❌ Error: {str(e)}"
        
    finally:
        # RAM free karne ke liye saari videos close karein
        for v in loaded_videos:
            try:
                v.close()
            except:
                pass
        for c in final_clips:
            try:
                c.close()
            except:
                pass
        gc.collect()

# Gradio Interface
with gr.Blocks(title="AutoClip AI") as demo:
    gr.Markdown("## 🎬 AutoClip AI - Automatic Video Cutter & Merger")
    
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

# Reload reset se bachne ke liye queue() zaroori hai
port = int(os.environ.get("PORT", 7860))
demo.queue(default_concurrency_limit=2).launch(server_name="0.0.0.0", server_port=port)
