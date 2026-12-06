import gradio as gr
import whisper
from moviepy.editor import VideoFileClip, concatenate_videoclips

model = whisper.load_model("tiny")

def create_fast_clips(video_files):
    if not video_files:
        return None
    
    all_selected_clips = []
    loaded_videos = []
    
    for video_path in video_files:
        video = VideoFileClip(video_path)
        if video.h > 720:
            video = video.resize(height=720)
        loaded_videos.append(video)
        video_clips = []
        
        if video.audio is not None:
            try:
                result = model.transcribe(video_path)
                for seg in result["segments"]:
                    if (seg["end"] - seg["start"]) > 2.0:
                        video_clips.append((seg["start"], seg["end"]))
                        if len(video_clips) >= 2:
                            break
            except:
                pass
                
        if not video_clips:
            d = video.duration
            if d > 4:
                video_clips = [(d*0.2, min(d*0.2 + 4, d))]
            else:
                video_clips = [(0, d)]
                
        for start, end in video_clips:
            all_selected_clips.append(video.subclip(start, end))
            
    final_video = concatenate_videoclips(all_selected_clips, method="compose")
    output_path = "fast_youtube_video.mp4"
    final_video.write_videofile(output_path, codec="libx264", audio_codec="aac", preset="ultrafast")
    
    for v in loaded_videos:
        v.close()
        
    return output_path

app = gr.Interface(
    fn=create_fast_clips,
    inputs=gr.File(file_count="multiple", file_types=["video"], label="1. एक साथ 2 से 4 वीडियो चुनें"),
    outputs=gr.Video(label="2. आपका नया YouTube वीडियो तैयार है"),
    title="⚡ AutoClip AI Turbo - Fast Video Maker",
    description="कई वीडियो अपलोड करें और सुपर-फास्ट स्पीड से बेस्ट क्लिप्स जोड़कर नया वीडियो बनाएं।"
)

app.launch(server_name="0.0.0.0", server_port=7860)
              
