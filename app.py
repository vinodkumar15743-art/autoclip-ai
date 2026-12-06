import os
import PIL.Image
if not hasattr(PIL.Image, 'ANTIALIAS'):
    PIL.Image.ANTIALIAS = PIL.Image.LANCZOS

import gradio as gr
from moviepy.editor import VideoFileClip, concatenate_videoclips

def process_videos(v1, v2, v3, v4, mode, video_format):
    video_files = [v for v in [v1, v2, v3, v4] if v is not None]
    
    if not video_files:
        return None, None, None, None, "❌ कृपया कम से कम 1 वीडियो अपलोड करें!"
    
    loaded_videos = []
    
    try:
        # साइज (16:9 या 9:16 Shorts) सेट करने का फंक्शन
        def format_clip(clip):
            if clip.h > 480:
                clip = clip.resize(height=480)
            if "Shorts" in video_format:
                w, h = clip.size
                target_w = int(h * 9 / 16)
                if target_w < w:
                    x_center = w / 2
                    clip = clip.crop(x1=x_center - target_w/2, x2=x_center + target_w/2)
            return clip

        # मोड 1: एक बड़े वीडियो से 4 अलग-अलग छोटी क्लिप्स निकालना
        if "अलग-अलग" in mode:
            path = video_files[0].name if hasattr(video_files[0], 'name') else str(video_files[0])
            if not os.path.exists(path):
                return None, None, None, None, "⚠️ फाइल सर्वर से हट गई है। 'Clear' दबाकर दोबारा चुनें।"
                
            video = VideoFileClip(path)
            loaded_videos.append(video)
            d = video.duration
            
            # बड़े वीडियो को 4 बराबर हिस्सों में बांटकर 4 क्लिप्स बनाना (हर क्लिप अधिकतम 15 सेकंड)
            part_len = d / 4
            clip_len = min(15, part_len)
            output_paths = []
            
            for i in range(4):
                start = i * part_len
                end = min(start + clip_len, d)
                if end - start > 1:
                    sub = format_clip(video.subclip(start, end))
                    out_file = f"/tmp/short_clip_{i+1}.mp4"
                    sub.write_videofile(out_file, codec="libx264", audio_codec="aac", preset="ultrafast", logger=None)
                    output_paths.append(out_file)
                else:
                    output_paths.append(None)
                    
            for v in loaded_videos:
                v.close()
                
            return output_paths[0], output_paths[1], output_paths[2], output_paths[3], "✅ बड़े वीडियो से 4 अलग-अलग क्लिप्स तैयार हैं! नीचे से चारों डाउनलोड करें।"

        # मोड 2: कई वीडियो से क्लिप्स निकालकर 1 वीडियो में जोड़ना
        else:
            all_selected_clips = []
            for video_path in video_files:
                path = video_path.name if hasattr(video_path, 'name') else str(video_path)
                if not os.path.exists(path):
                    return None, None, None, None, "⚠️ फाइल सर्वर से हट गई है। 'Clear' दबाकर दोबारा चुनें।"
                    
                video = format_clip(VideoFileClip(path))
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
            output_path = "/tmp/combined_youtube_video.mp4"
            final_video.write_videofile(output_path, codec="libx264", audio_codec="aac", preset="ultrafast", logger=None)
            
            for v in loaded_videos:
                v.close()
                
            return output_path, None, None, None, f"✅ {len(video_files)} वीडियो को जोड़कर 1 नया वीडियो तैयार है!"

    except Exception as e:
        for v in loaded_videos:
            try:
                v.close()
            except:
                pass
        return None, None, None, None, f"⚠️ एरर आया: {str(e)}"

port = int(os.environ.get("PORT", 7860))

app = gr.Interface(
    fn=process_videos,
    inputs=[
        gr.File(file_types=["video"], label="वीडियो 1 चुनें (बड़े वीडियो के लिए सिर्फ यही चुनें)"),
        gr.File(file_types=["video"], label="वीडियो 2 (सिर्फ जोड़ने के लिए)"),
        gr.File(file_types=["video"], label="वीडियो 3 (सिर्फ जोड़ने के लिए)"),
        gr.File(file_types=["video"], label="वीडियो 4 (सिर्फ जोड़ने के लिए)"),
        gr.Radio(
            choices=[
                "1 बड़े वीडियो से 4 अलग-अलग छोटी क्लिप्स निकालें",
                "कई वीडियो से क्लिप्स जोड़कर 1 नया वीडियो बनाएं"
            ],
            value="1 बड़े वीडियो से 4 अलग-अलग छोटी क्लिप्स निकालें",
            label="आप क्या करना चाहते हैं?"
        ),
        gr.Radio(
            choices=["YouTube Shorts / Reels (9:16)", "Normal YouTube Video (16:9)"],
            value="YouTube Shorts / Reels (9:16)",
            label="वीडियो का साइज चुनें"
        )
    ],
    outputs=[
        gr.File(label="क्लिप 1 / फाइनल वीडियो (यहाँ से डाउनलोड करें)"),
        gr.File(label="क्लिप 2 (डाउनलोड करें)"),
        gr.File(label="क्लिप 3 (डाउनलोड करें)"),
        gr.File(label="क्लिप 4 (डाउनलोड करें)"),
        gr.Textbox(label="स्टेटस (Status)")
    ],
    title="⚡ AutoClip AI All-in-One Studio",
    description="बड़े वीडियो से 4 अलग-अलग Shorts क्लिप्स निकालें या कई वीडियो जोड़कर नया वीडियो बनाएं।"
)

app.launch(server_name="0.0.0.0", server_port=port)
