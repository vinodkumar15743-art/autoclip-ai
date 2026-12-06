import os
import PIL.Image
if not hasattr(PIL.Image, 'ANTIALIAS'):
    PIL.Image.ANTIALIAS = PIL.Image.LANCZOS

import gradio as gr
from moviepy.editor import VideoFileClip, concatenate_videoclips

def create_fast_clips(v1, v2, v3, v4, video_format):
    # चारों बॉक्स में से जो भी वीडियो डाले गए हैं उन्हें इकट्ठा करें
    video_files = [v for v in [v1, v2, v3, v4] if v is not None]
    
    if not video_files:
        return None, None, "❌ कृपया कम से कम 1 या 2 वीडियो अपलोड करें!"
    
    all_selected_clips = []
    loaded_videos = []
    
    try:
        for video_path in video_files:
            path = video_path.name if hasattr(video_path, 'name') else str(video_path)
            
            if not os.path.exists(path):
                return None, None, "⚠️ पुरानी फाइल सर्वर से हट गई है। कृपया 'Clear' दबाकर वीडियो दोबारा चुनें।"
                
            video = VideoFileClip(path)
            
            # 512MB RAM बचाने के लिए वीडियो को 480p पर सेट करना
            if video.h > 480:
                video = video.resize(height=480)
                
            # YouTube Shorts (9:16) के लिए सेंटर से क्रॉप करना
            if "Shorts" in video_format:
                w, h = video.size
                target_w = int(h * 9 / 16)
                if target_w < w:
                    x_center = w / 2
                    video = video.crop(x1=x_center - target_w/2, x2=x_center + target_w/2)
                    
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
            
        return output_path, output_path, f"✅ बधाई हो! {len(video_files)} वीडियो को जोड़कर नया वीडियो तैयार है!"
        
    except Exception as e:
        for v in loaded_videos:
            try:
                v.close()
            except:
                pass
        return None, None, f"⚠️ एरर आया: {str(e)}"

port = int(os.environ.get("PORT", 7860))

app = gr.Interface(
    fn=create_fast_clips,
    inputs=[
        gr.File(file_types=["video"], label="वीडियो 1 चुनें (ज़रूरी)"),
        gr.File(file_types=["video"], label="वीडियो 2 चुनें (वैकल्पिक)"),
        gr.File(file_types=["video"], label="वीडियो 3 चुनें (वैकल्पिक)"),
        gr.File(file_types=["video"], label="वीडियो 4 चुनें (वैकल्पिक)"),
        gr.Radio(
            choices=["Normal YouTube Video (16:9)", "YouTube Shorts / Reels (9:16)"],
            value="Normal YouTube Video (16:9)",
            label="वीडियो का साइज चुनें"
        )
    ],
    outputs=[
        gr.Video(label="वीडियो प्रीव्यू (यहाँ देखें)"),
        gr.File(label="सीधा डाउनलोड करें (Direct Download File)"),
        gr.Textbox(label="स्टेटस (Status)")
    ],
    title="⚡ AutoClip AI Pro - 4-Video Mixer",
    description="चारों बॉक्स में अलग-अलग वीडियो अपलोड करें, साइज चुनें और एक क्लिक में नया वीडियो बनाएं।"
)

app.launch(server_name="0.0.0.0", server_port=port)
        
