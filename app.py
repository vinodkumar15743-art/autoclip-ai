import os
import gradio as gr
from gradio_client import Client

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")

def generate_via_colab(colab_url, prompt, lang, fmt, gemini_key):
    url = colab_url.strip()
    g_key = gemini_key.strip() or GEMINI_API_KEY
    if not url:
        return None, "❌ Pehle Google Colab se mila 'https://....gradio.live' link yahan paste karein!"
    if not prompt.strip():
        return None, "❌ Video ka topic ya prompt likhein!"
    try:
        client = Client(url)
        res = client.predict(prompt, lang, fmt, g_key, fn_index=0)
        result_video, status_msg = res[0], res[1]
        if isinstance(result_video, dict):
            result_video = result_video.get("video") or result_video.get("path")
        return result_video, status_msg
    except Exception as e:
        return None, f"❌ Colab Connection Error: {str(e)}"

demo = gr.Interface(
    fn=generate_via_colab,
    inputs=[
        gr.Textbox(label="1. Google Colab Live URL (https://....gradio.live)", placeholder="Colab wala link yahan paste karein..."),
        gr.Textbox(label="2. Video Topic / Prompt", lines=3, placeholder="e.g. Technician assembling a gaming PC with RGB lights..."),
        gr.Radio(["Hindi", "English"], value="Hindi", label="Voice Language"),
        gr.Radio(["9:16 (Shorts)", "16:9 (YouTube)"], value="9:16 (Shorts)", label="Video Size"),
        gr.Textbox(label="Gemini API Key", type="password", value=GEMINI_API_KEY)
    ],
    outputs=[gr.Video(label="Real AI Generated Video"), gr.Textbox(label="Status")],
    title="🎬 AutoClip AI — GPU Connected Video Studio"
)

demo.queue(default_concurrency_limit=1).launch(server_name="0.0.0.0", server_port=int(os.environ.get("PORT", 7860)))
