import os
import PIL.Image
if not hasattr(PIL.Image, 'ANTIALIAS'):
    PIL.Image.ANTIALIAS = PIL.Image.LANCZOS

import gradio as gr
from moviepy.editor import VideoFileClip, concatenate_videoclips

def create_fast_clips(video_files):
    if not video_files:
        return None, "❌ कृपया पहले अपनी गैलरी से नए वीडियो चुनें!"
    
    all_selected_clips = []
    loaded_videos = []
    
    try:
        for video_path in video_files:
            path = video_path.name if hasattr(video_path, 'name') else str(video_path)
            
            # चेक करें कि फाइल सर्वर पर मौजूद है या नहीं
            if not os.path.exists(path):
                return None, "⚠️ पुरानी फाइल सर्वर से हट गई है। कृपया 'Clear' दबाकर गैलरी से वीडियो दोबारा चुनें।"
                
            video = VideoFileClip(path)
            
            if video.h > 480:
                video = video.resize(height=480)
            loaded_videos.append(video)
            
            d = video.duration
            if d > 8:
                clips_times = [(d*0.1, d*0.1 + 3), (d*0.5, d*0.5 + 3)]
            elif d > 3:
                clips_times = [(0, 3)]
            else:
                clips_times = [(0, d)]
                
            for start, end in clips_times:
                all_selected_clips.append(video.subclip(start, end))
                
        final_video = concatenate_videoclips(all_selected_clips, method="compose")
        output_path = "/tmp/fast_youtube_video.mp4"
        final_video.write_videofile(output_path, codec="libx264", audio_codec="aac", preset="ultrafast", logger=None)
        
        for v in loaded_videos:
            v.close()
            
        return output_path, "✅ बधाई हो! आपका नया वीडियो तैयार है! ऊपर डाउनलोड (⬇️) बटन से सेव करें।"
        
    except Exception as e:
        for v in loaded_videos:
            try:
                v.close()
            except:
                pass
        return None, f"⚠️ एरर आया: {str(e)}"

port = int(os.environ.get("PORT", 7860))

app = gr.Interface(
    fn=create_fast_clips,
    inputs=gr.File(file_count="multiple", file_types=["video"], label="1. एक साथ 2 से 4 वीडियो चुनें"),
    outputs=[
        gr.Video(label="2. आपका नया YouTube वीडियो तैयार है"),
        gr.Textbox(label="स्टेटस (Status)")
    ],
    title="⚡ AutoClip AI Turbo - Fast Video Maker",
    description="कई वीडियो अपलोड करें और सुपर-फास्ट स्पीड से बेस्ट क्लिप्स जोड़कर नया वीडियो बनाएं।"
)

app.launch(server_name="0.0.0.0", server_port=port)
        
