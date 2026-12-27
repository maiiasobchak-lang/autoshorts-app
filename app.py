import streamlit as st
import subprocess
import os
import json
import tempfile
import requests
import imageio_ffmpeg
from openai import OpenAI
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

FFMPEG_BIN = imageio_ffmpeg.get_ffmpeg_exe()

st.set_page_config(page_title="AutoShorts AI Studio", page_icon="🎬", layout="wide")

st.markdown("""
<style>
    .stApp {
        background: radial-gradient(circle at top right, #1e1248 0%, #0d0f17 48%, #08090d 100%);
        color: #ffffff;
    }
    header[data-testid="stHeader"] {
        background-color: rgba(13, 15, 23, 0.85) !important;
        backdrop-filter: blur(12px) !important;
        border-bottom: 1px solid rgba(255, 255, 255, 0.08) !important;
    }
    header[data-testid="stHeader"] * {
        color: #f3f4f6 !important;
    }
    [data-testid="stSidebar"] {
        background-color: rgba(22, 26, 42, 0.65) !important;
        backdrop-filter: blur(18px) !important;
        -webkit-backdrop-filter: blur(18px) !important;
        border-right: 1px solid rgba(168, 85, 247, 0.25) !important;
    }
    [data-testid="stSidebar"] h2, [data-testid="stSidebar"] h3 {
        color: #ffffff !important;
        font-size: 1.35rem !important;
    }
    [data-testid="stSidebar"] label, [data-testid="stSidebar"] summary, [data-testid="stSidebar"] p {
        color: #f3f4f6 !important;
        font-size: 1.05rem !important;
        font-weight: 500 !important;
    }
    [data-testid="stSidebar"] [data-testid="stExpander"] {
        background: rgba(255, 255, 255, 0.07) !important;
        backdrop-filter: blur(12px) !important;
        border: 1px solid rgba(255, 255, 255, 0.14) !important;
        border-radius: 12px !important;
        margin-bottom: 10px !important;
    }
    [data-testid="stSidebar"] input {
        background-color: rgba(10, 12, 20, 0.75) !important;
        color: #ffffff !important;
        font-size: 1rem !important;
        border: 1px solid rgba(168, 85, 247, 0.4) !important;
    }
    .hero-title { font-size: 2.8rem; font-weight: 800; background: linear-gradient(90deg, #ff4b4b 0%, #a855f7 50%, #06b6d4 100%); -webkit-background-clip: text; -webkit-text-fill-color: transparent; margin-bottom: 0.3rem; }
    .hero-subtitle { font-size: 1.15rem; color: #d1d5db; margin-bottom: 1.5rem; }
    .feature-card { background: rgba(255, 255, 255, 0.05); backdrop-filter: blur(10px); border: 1px solid rgba(255, 255, 255, 0.1); border-radius: 14px; padding: 18px; text-align: center; }
    .feature-icon { font-size: 1.9rem; margin-bottom: 6px; }
    .feature-title { font-weight: 700; font-size: 1.05rem; color: #ffffff; }
    .feature-desc { font-size: 0.9rem; color: #d1d5db; }
    [data-testid="stFileUploaderDropzone"] { background: rgba(168, 85, 247, 0.08) !important; border: 2px dashed rgba(168, 85, 247, 0.5) !important; border-radius: 16px !important; padding: 24px !important; color: #ffffff !important; }
    [data-testid="stFileUploaderDropzone"] button { background: #8b5cf6 !important; color: #ffffff !important; border: none !important; font-weight: 600 !important; }
    div.stButton > button[kind="primary"] { background: linear-gradient(90deg, #ec4899 0%, #8b5cf6 100%) !important; border: none !important; border-radius: 12px !important; font-weight: 700 !important; font-size: 1.1rem !important; color: #ffffff !important; }
    footer {visibility: hidden;}
</style>
""", unsafe_allow_html=True)

# --- СЛОВНИК ПЕРЕКЛАДІВ (UA / EN) ---
TEXTS = {
    "Українська": {
        "subtitle": "Розумна студія нарізки фільмів, стрімів та відео у вірусні YouTube Shorts і TikTok (9:16) із субтитрами.",
        "c1_t": "ШІ-пошук хітів", "c1_d": "Автоматично знаходить найцікавіші сцени",
        "c2_t": "Формат 9:16 + Субтитри", "c2_d": "Вертикальний монтаж 1080×1920 із титрами",
        "c3_t": "Автопостинг у 1 клік", "c3_d": "Миттєва публікація в YouTube та TikTok",
        "sidebar_title": "## ⚙️ Панель керування",
        "ui_lang_label": "🌐 Мова інтерфейсу",
        "exp_openai": "🔑 1. Ключ OpenAI",
        "exp_yt": "📺 2. Підключення YouTube Shorts",
        "yt_file": "Файл client_secrets.json",
        "yt_priv": "Доступ до відео",
        "priv_opts": ["Для всіх (Публічне)", "Приватне (Тільки я)", "За посиланням"],
        "exp_tt": "🎵 3. Підключення TikTok",
        "clip_settings": "### 🎛️ Налаштування кліпів",
        "num_clips": "Кількість кліпів",
        "clip_dur": "Тривалість кліпу",
        "dur_opts": ["15–25 секунд", "25–45 секунд", "45–60 секунд"],
        "sub_lang": "Мова субтитрів та описів",
        "step1": "### 📂 Крок 1: Завантаж відео для нарізки",
        "upload_lbl": "Обери відеофайл із комп'ютера або перетягни його сюди (MP4, MOV, MKV)",
        "start_btn": "🚀 Запустити AI-нарізку кліпів",
        "err_key": "⚠️ Встав свій **OpenAI API Key** у лівій панелі керування!",
        "step2": "### 🔥 Крок 2: Готові вертикальні кліпи (9:16)",
        "dl_btn": "⬇️ Зберегти відео на Mac",
        "yt_btn": "📺 Опублікувати в YouTube Shorts",
        "tt_btn": "🎵 Відправити в TikTok"
    },
    "English": {
        "subtitle": "Smart AI studio for cutting movies, streams, and videos into viral YouTube Shorts & TikToks (9:16) with captions.",
        "c1_t": "AI Viral Finder", "c1_d": "Automatically detects the most engaging scenes",
        "c2_t": "9:16 Vertical + Captions", "c2_d": "1080×1920 vertical render with bold subtitles",
        "c3_t": "1-Click Auto-Post", "c3_d": "Instant upload to YouTube Shorts & TikTok",
        "sidebar_title": "## ⚙️ Control Panel",
        "ui_lang_label": "🌐 Interface Language",
        "exp_openai": "🔑 1. OpenAI API Key",
        "exp_yt": "📺 2. Connect YouTube Shorts",
        "yt_file": "Upload client_secrets.json",
        "yt_priv": "Video Visibility",
        "priv_opts": ["Public", "Private", "Unlisted"],
        "exp_tt": "🎵 3. Connect TikTok",
        "clip_settings": "### 🎛️ Clip Settings",
        "num_clips": "Number of clips",
        "clip_dur": "Clip duration",
        "dur_opts": ["15–25 seconds", "25–45 seconds", "45–60 seconds"],
        "sub_lang": "Subtitles & Metadata Language",
        "step1": "### 📂 Step 1: Upload Video to Cut",
        "upload_lbl": "Choose a video file from your Mac or drag and drop here (MP4, MOV, MKV)",
        "start_btn": "🚀 Start AI Clip Generation",
        "err_key": "⚠️ Please enter your **OpenAI API Key** in the left sidebar!",
        "step2": "### 🔥 Step 2: Ready Vertical Clips (9:16)",
        "dl_btn": "⬇️ Save Video to Mac",
        "yt_btn": "📺 Publish to YouTube Shorts",
        "tt_btn": "🎵 Send to TikTok Drafts"
    }
}
with st.sidebar:
    ui_lang = st.radio("🌐 Мова / Language", ["Українська", "English"], horizontal=True)
    t = TEXTS[ui_lang]
    st.markdown(t["sidebar_title"])
    with st.expander(t["exp_openai"], expanded=True):
        openai_key = st.text_input("OpenAI API Key", type="password", placeholder="sk-...")
    with st.expander(t["exp_yt"], expanded=False):
        yt_secrets_file = st.file_uploader(t["yt_file"], type=["json"])
        yt_privacy_sel = st.selectbox(t["yt_priv"], t["priv_opts"], index=0)
        yt_privacy = "public" if "Публічне" in yt_privacy_sel or "Public" in yt_privacy_sel else ("private" if "Приватне" in yt_privacy_sel or "Private" in yt_privacy_sel else "unlisted")
    with st.expander(t["exp_tt"], expanded=False):
        tiktok_token = st.text_input("TikTok Access Token", type="password", placeholder="act....")
    st.divider()
    st.markdown(t["clip_settings"])
    num_clips = st.slider(t["num_clips"], min_value=1, max_value=10, value=3)
    clip_duration = st.selectbox(t["clip_dur"], t["dur_opts"], index=1)
    sub_lang = st.selectbox(t["sub_lang"], ["Українська", "English"], index=0 if ui_lang == "Українська" else 1)

st.markdown('<div class="hero-title">🎬 AutoShorts AI Studio</div>', unsafe_allow_html=True)
st.markdown(f'<div class="hero-subtitle">{t["subtitle"]}</div>', unsafe_allow_html=True)

c1, c2, c3 = st.columns(3)
with c1:
    st.markdown(f'<div class="feature-card"><div class="feature-icon">🧠</div><div class="feature-title">{t["c1_t"]}</div><div class="feature-desc">{t["c1_d"]}</div></div>', unsafe_allow_html=True)
with c2:
    st.markdown(f'<div class="feature-card"><div class="feature-icon">📱</div><div class="feature-title">{t["c2_t"]}</div><div class="feature-desc">{t["c2_d"]}</div></div>', unsafe_allow_html=True)
with c3:
    st.markdown(f'<div class="feature-card"><div class="feature-icon">🚀</div><div class="feature-title">{t["c3_t"]}</div><div class="feature-desc">{t["c3_d"]}</div></div>', unsafe_allow_html=True)

st.write("")

def format_srt_time(seconds):
    hrs, mins, secs = int(seconds // 3600), int((seconds % 3600) // 60), int(seconds % 60)
    millis = int((seconds - int(seconds)) * 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{millis:03d}"

def create_clip_srt(segments, start_t, end_t, srt_path):
    srt_content, idx = [], 1
    for seg in segments:
        if seg.end > start_t and seg.start < end_t:
            adj_start, adj_end = max(0, seg.start - start_t), min(end_t - start_t, seg.end - start_t)
            if adj_end > adj_start:
                srt_content.append(f"{idx}\n{format_srt_time(adj_start)} --> {format_srt_time(adj_end)}\n{seg.text.strip().upper()}\n")
                idx += 1
    with open(srt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(srt_content))

def render_vertical_video(input_video, start_sec, end_sec, srt_path, output_video):
    duration = end_sec - start_sec
    escaped_srt = srt_path.replace("\\", "/").replace(":", "\\:")
    vf_filter = (
        f"[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=25:10[bg];"
        f"[0:v]scale=1080:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,"
        f"subtitles='{escaped_srt}':force_style='FontName=Arial,FontSize=18,PrimaryColour=&H0000FFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=1,Alignment=2,MarginV=120'"
    )
    subprocess.run([FFMPEG_BIN, "-y", "-ss", str(start_sec), "-t", str(duration), "-i", input_video, "-filter_complex", vf_filter, "-c:v", "libx264", "-preset", "fast", "-crf", "23", "-c:a", "aac", "-b:a", "128k", output_video], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)

def upload_to_youtube(video_path, title, description, secrets_bytes, privacy="public"):
    with tempfile.NamedTemporaryFile(delete=False, suffix=".json") as tmp_sec:
        tmp_sec.write(secrets_bytes)
        sec_path = tmp_sec.name
    try:
        flow = InstalledAppFlow.from_client_secrets_file(sec_path, ["https://googleapis.com"])
        youtube = build("youtube", "v3", credentials=flow.run_local_server(port=0))
        body = {"snippet": {"title": title[:95], "description": description + "\n\n#shorts #viral", "categoryId": "24"}, "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False}}
        response = youtube.videos().insert(part="snippet,status", body=body, media_body=MediaFileUpload(video_path, chunksize=-1, resumable=True, mimetype="video/mp4")).execute()
        return f"https://youtube.com{response['id']}"
    finally:
        if os.path.exists(sec_path):
            os.remove(sec_path)

def upload_to_tiktok(video_path, title, access_token):
    file_size = os.path.getsize(video_path)
    headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json; charset=UTF-8"}
    payload = {"source_info": {"source": "FILE_UPLOAD", "video_size": file_size, "chunk_size": file_size, "total_chunk_count": 1}}
    res = requests.post("https://tiktokapis.com", headers=headers, json=payload).json()
    if "data" not in res or "upload_url" not in res["data"]:
        raise Exception(f"TikTok API Error: {res}")
    with open(video_path, "rb") as f:
        video_data = f.read()
    put_res = requests.put(res["data"]["upload_url"], headers={"Content-Range": f"bytes 0-{file_size-1}/{file_size}", "Content-Type": "video/mp4"}, data=video_data)
    if put_res.status_code not in (200, 201):
        raise Exception(f"TikTok upload failed: {put_res.text}")
    return True

st.markdown(t["step1"])
uploaded_video = st.file_uploader(t["upload_lbl"], type=["mp4", "mov", "mkv"])

if "generated_clips" not in st.session_state:
    st.session_state.generated_clips = []

if uploaded_video is not None:
    col_vid, col_info = st.columns([1.4, 1])
    with col_vid:
        st.video(uploaded_video)
    with col_info:
        st.info(f"**File:** {uploaded_video.name}\n\n**Size:** {round(uploaded_video.size / (1024 * 1024), 1)} MB\n\n**Clips:** {num_clips}\n\n**Language:** {sub_lang}")
        start_btn = st.button(t["start_btn"], type="primary", use_container_width=True)

    if start_btn:
        if not openai_key:
            st.error(t["err_key"])
        else:
            client = OpenAI(api_key=openai_key)
            progress = st.progress(0, text="⏳ 0%...")
            temp_dir = tempfile.mkdtemp()
            input_path = os.path.join(temp_dir, uploaded_video.name)
            with open(input_path, "wb") as f:
                f.write(uploaded_video.read())
            try:
                progress.progress(15, text="🎵 1/4: Extracting audio...")
                audio_path = os.path.join(temp_dir, "audio.mp3")
                subprocess.run([FFMPEG_BIN, "-y", "-i", input_path, "-vn", "-acodec", "libmp3lame", "-b:a", "64k", audio_path], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
                progress.progress(35, text="🗣️ 2/4: Transcribing speech...")
                with open(audio_path, "rb") as audio_file:
                    transcript = client.audio.transcriptions.create(model="whisper-1", file=audio_file, response_format="verbose_json")
                segments = transcript.segments
                full_text = "\n".join([f"[{s.start:.1f}s - {s.end:.1f}s]: {s.text}" for s in segments])
                progress.progress(60, text="🧠 3/4: Finding viral moments...")
                target_lang = "Ukrainian" if sub_lang == "Українська" else "English"
                prompt = f"""Find {num_clips} most viral moments ({clip_duration}) from this transcript. Language for title & description: {target_lang}. Return strictly JSON with "clips" list ("start", "end", "title", "description"). Transcript:\n{full_text[:15000]}"""
                gpt_res = client.chat.completions.create(model="gpt-4o-mini", messages=[{"role": "user", "content": prompt}], response_format={"type": "json_object"})
                clips_data = json.loads(gpt_res.choices[0].message.content).get("clips", [])
                st.session_state.generated_clips = []
                for idx, clip in enumerate(clips_data):
                    progress.progress(60 + int(((idx + 1) / len(clips_data)) * 35), text=f"✂️ 4/4: Rendering clip {idx+1}/{len(clips_data)}...")
                    srt_file = os.path.join(temp_dir, f"clip_{idx}.srt")
                    out_file = os.path.join(temp_dir, f"short_{idx+1}.mp4")
                    create_clip_srt(segments, clip["start"], clip["end"], srt_file)
                    render_vertical_video(input_path, clip["start"], clip["end"], srt_file, out_file)
                    st.session_state.generated_clips.append({"path": out_file, "title": clip["title"], "description": clip["description"], "duration": round(clip["end"] - clip["start"], 1)})
                progress.progress(100, text="✅ Done! / Готово!")
            except Exception as e:
                st.error(f"❌ Error: {e}")

if st.session_state.generated_clips:
    st.divider()
    st.markdown(t["step2"])
    cols = st.columns(min(len(st.session_state.generated_clips), 3))
    for i, clip_info in enumerate(st.session_state.generated_clips):
        with cols[i % 3]:
            st.video(clip_info["path"])
            st.caption(f"⏱️ {clip_info['duration']}s")
            new_title = st.text_input(f"Title #{i+1}", value=clip_info["title"], key=f"t_{i}")
            new_desc = st.text_area(f"Description #{i+1}", value=clip_info["description"], height=90, key=f"d_{i}")
            with open(clip_info["path"], "rb") as f_dl:
                st.download_button(t["dl_btn"], data=f_dl, file_name=f"AutoShort_{i+1}.mp4", mime="video/mp4", key=f"dl_{i}", use_container_width=True)
            if st.button(t["yt_btn"], key=f"yt_{i}", use_container_width=True):
                if not yt_secrets_file:
                    st.warning("Upload client_secrets.json!")
                else:
                    with st.spinner("Uploading..."):
                        try:
                            yt_url = upload_to_youtube(clip_info["path"], new_title, new_desc, yt_secrets_file.getvalue(), yt_privacy)
                            st.success(f"Done! {yt_url}")
                        except Exception as e:
                            st.error(f"YouTube Error: {e}")
            if st.button(t["tt_btn"], key=f"tt_{i}", use_container_width=True):
                if not tiktok_token:
                    st.warning("Enter TikTok Access Token!")
                else:
                    with st.spinner("Sending..."):
                        try:
                            upload_to_tiktok(clip_info["path"], new_title, tiktok_token)
                            st.success("Sent to TikTok Drafts!")
                        except Exception as e:
                            st.error(f"TikTok Error: {e}")

