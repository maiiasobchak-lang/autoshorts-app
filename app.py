import hashlib, hmac, json, math, os, secrets, shutil, sqlite3, subprocess, tempfile, urllib.parse, uuid

import imageio_ffmpeg
import requests
import streamlit as st
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from openai import OpenAI

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
EXTS = (".mp4", ".mov", ".mkv")

CONFIG = """[server]
maxUploadSize = 5120
maxMessageSize = 5120

[theme]
base = "dark"
primaryColor = "#FFD23F"
backgroundColor = "#0F1117"
secondaryBackgroundColor = "#181C26"
textColor = "#F4F4F6"
"""
if not os.path.exists(".streamlit/config.toml"):
    os.makedirs(".streamlit", exist_ok=True)
    with open(".streamlit/config.toml", "w", encoding="utf-8") as f:
        f.write(CONFIG)

st.set_page_config(page_title="AutoShorts AI Studio", page_icon="🎬", layout="wide")

st.markdown("""<style>
@import url('https://googleapis.com');
html, body, [class*="st-"]:not([data-testid="stIconMaterial"]) { font-family: 'Inter', sans-serif; }
h1, h2, h3 { font-family: 'Unbounded', sans-serif !important; letter-spacing: -.02em; }
.block-container { max-width: 1180px; padding-top: 2.5rem; }
[data-testid="stSidebar"] { background-color: #141821; border-right: 1px solid #262C3A; }
button[kind="primary"] { background: linear-gradient(90deg, #FFD23F 0%, #FF9F1C 100%) !important; color: #0F1117 !important; font-weight: 700 !important; border: none !important; }
.stButton button { border-radius: 12px; min-height: 44px; font-weight: 600; }
.social-box { background: #1E2433; border: 1px solid #2E364A; border-radius: 14px; padding: 14px; margin-bottom: 12px; }
.status-ok { color: #10B981; font-weight: 700; font-size: 0.9rem; }
[data-testid="stFileUploaderDropzone"] { border: 2px dashed #FFD23F !important; border-radius: 16px !important; background: rgba(255, 210, 63, 0.04) !important; padding: 30px !important; }
</style>""", unsafe_allow_html=True)

TEXTS = {
    "Українська": dict(
        tag="Завантаж фільм або відео — ШІ наріже вертикальні кліпи, додасть субтитри, музику та сам опублікує в YouTube і TikTok.",
        out="Вийти",
        socials="🔗 Підключені акаунти",
        yt_connect="🔴 Підключити YouTube",
        yt_ok="✅ YouTube підключено",
        tt_connect="🎵 Підключити TikTok",
        tt_ok="✅ TikTok підключено",
        auto_pub="⚡ Автоматично публікувати кліпи одразу після нарізки",
        source="Джерело відео",
        upload="Завантажити файл (до 5 ГБ)",
        url_mode="Пряме посилання на відео (для файлів 2+ ГБ)",
        url_ph="Встав пряме посилання на .mp4 (наприклад, з Google Drive / Dropbox)",
        drop="Перетягни MP4, MOV або MKV сюди",
        num="Кількість кліпів",
        dur="Тривалість кліпу",
        durs=["15–25 секунд", "25–45 секунд", "45–60 секунд"],
        lang="Мова субтитрів та описів",
        music="Фонова музика",
        music_opts=["Без музики", "Енергійний біт (Action)", "Драматична / Напружена", "Спокійний Lo-Fi"],
        music_vol="Гучність фонової музики (%)",
        start="🚀 Створити та обробити кліпи",
        clips="🔥 Готові вертикальні кліпи (9:16)",
        save="⬇️ Зберегти на пристрій",
        yt="📺 Опублікувати в YouTube",
        tt="🎵 Опублікувати в TikTok",
        done="Готово!",
        a="1/4: Витягую та стискаю аудіо...",
        b="2/4: ШІ розпізнає мову...",
        c="3/4: Шукаю найкращі сцени...",
        d="4/4: Монтую кліп",
    ),
    "English": dict(
        tag="Upload a movie or long video — AI cuts vertical clips, adds captions, background music, and auto-posts to YouTube & TikTok.",
        out="Sign out",
        socials="🔗 Connected Accounts",
        yt_connect="🔴 Connect YouTube",
        yt_ok="✅ YouTube Connected",
        tt_connect="🎵 Connect TikTok",
        tt_ok="✅ TikTok Connected",
        auto_pub="⚡ Auto-publish clips immediately after rendering",
        source="Video Source",
        upload="Upload File (up to 5 GB)",
        url_mode="Direct Video Link (best for 2+ GB files)",
        url_ph="Paste direct .mp4 link",
        drop="Drag & drop MP4, MOV, or MKV here",
        num="Number of clips",
        dur="Clip duration",
        durs=["15–25 seconds", "25–45 seconds", "45–60 seconds"],
        lang="Subtitles & Metadata Language",
        music="Background Music",
        music_opts=["No Music", "Energetic Beat (Action)", "Dramatic / Suspense", "Chill Lo-Fi"],
        music_vol="Background Music Volume (%)",
        start="🚀 Create & Process Clips",
        clips="🔥 Ready Vertical Clips (9:16)",
        save="⬇️ Save to Device",
        yt="📺 Publish to YouTube",
        tt="🎵 Publish to TikTok",
        done="Done!",
        a="1/4: Extracting & compressing audio...",
        b="2/4: AI transcribing speech...",
        c="3/4: Finding best moments...",
        d="4/4: Rendering clip",
    )
}

def db_accounts():
    db = sqlite3.connect("users.db")
    db.execute("CREATE TABLE IF NOT EXISTS accounts(email TEXT PRIMARY KEY, name TEXT, salt BLOB, hash BLOB)")
    return db

def hash_password(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)

def register(name, email, password):
    salt = secrets.token_bytes(16)
    db = db_accounts()
    try:
        with db:
            db.execute("INSERT INTO accounts VALUES(?,?,?,?)", (email, name, salt, hash_password(password, salt)))
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        db.close()

def check_login(email, password):
    db = db_accounts()
    row = db.execute("SELECT name, salt, hash FROM accounts WHERE email=?", (email,)).fetchone()
    db.close()
    if row and hmac.compare_digest(row[2], hash_password(password, row[1])):
        return row[0]

def get_secret(key, default=""):
    try:
        return st.secrets.get(key, default)
    except Exception:
        return default

SERVER_OPENAI_KEY = get_secret("OPENAI_API_KEY")
YT_CLIENT_ID = get_secret("YOUTUBE_CLIENT_ID")
YT_CLIENT_SECRET = get_secret("YOUTUBE_CLIENT_SECRET")
TT_CLIENT_KEY = get_secret("TIKTOK_CLIENT_KEY")
TT_CLIENT_SECRET = get_secret("TIKTOK_CLIENT_SECRET")
APP_URL = get_secret("APP_URL", "http://localhost:8501").rstrip("/")

params = st.query_params
if "code" in params and "state" in params:
    code, state = params["code"], params["state"]
    if state == "youtube_oauth" and YT_CLIENT_ID and YT_CLIENT_SECRET:
        try:
            client_cfg = {"web": {"client_id": YT_CLIENT_ID, "client_secret": YT_CLIENT_SECRET,
                                  "auth_uri": "https://google.com",
                                  "token_uri": "https://googleapis.com"}}
            flow = Flow.from_client_config(client_cfg, scopes=["https://googleapis.com"], redirect_uri=APP_URL)
            flow.fetch_token(code=code)
            st.session_state.yt_creds = flow.credentials
            st.query_params.clear()
        except Exception as e:
            st.error(f"YouTube Auth Error: {e}")
    elif state == "tiktok_oauth" and TT_CLIENT_KEY and TT_CLIENT_SECRET:
        try:
            res = requests.post("https://tiktokapis.com", data={
                "client_key": TT_CLIENT_KEY, "client_secret": TT_CLIENT_SECRET,
                "code": code, "grant_type": "authorization_code", "redirect_uri": APP_URL
            }, timeout=30).json()
            if "access_token" in res:
                st.session_state.tt_token = res["access_token"]
                st.query_params.clear()
        except Exception as e:
            st.error(f"TikTok Auth Error: {e}")

lang_ui = st.sidebar.radio("🌐 Мова / Language", list(TEXTS), horizontal=True)
t = TEXTS[lang_ui]
uk = lang_ui == "Українська"
def tr(ua, en): return ua if uk else en

if "user" not in st.session_state:
    c1, c2 = st.columns([1.2, 1], gap="large")
    with c1:
        st.title("🎬 AutoShorts AI Studio")
        st.subheader(t["tag"])
    with c2:
        tab_in, tab_up = st.tabs([tr("Вхід", "Sign in"), tr("Реєстрація", "Sign up")])
        with tab_in, st.form("signin"):
            em = st.text_input("Email").strip().lower()
            pw = st.text_input(tr("Пароль", "Password"), type="password")
            if st.form_submit_button(tr("Увійти в студію", "Enter Studio"), type="primary", use_container_width=True):
                u = check_login(em, pw)
                if u:
                    st.session_state.user = u
                    st.rerun()
                st.error(tr("Невірний email або пароль.", "Invalid email or password."))
        with tab_up, st.form("signup"):
            nm = st.text_input(tr("Ваше ім'я", "Your Name")).strip()
            em2 = st.text_input("Email", key="reg_em").strip().lower()
            pw1 = st.text_input(tr("Пароль (мін. 8 символів)", "Password (8+ chars)"), type="password", key="reg_p1")
            pw2 = st.text_input(tr("Повторіть пароль", "Repeat password"), type="password", key="reg_p2")
            if st.form_submit_button(tr("Створити акаунт", "Create Account"), type="primary", use_container_width=True):
                if not nm or "@" not in em2:
                    st.error(tr("Введіть ім'я та коректний email.", "Enter name and valid email."))
                elif len(pw1) < 8 or pw1 != pw2:
                    st.error(tr("Паролі не збігаються або коротші за 8 символів.", "Passwords must match (8+ chars)."))
                elif not register(nm, em2, pw1):
                    st.error(tr("Цей email вже зареєстровано.", "Email already exists."))
                else:
                    st.session_state.user = nm
                    st.rerun()
    st.stop()
def ffmpeg(*args):
    r = subprocess.run([FFMPEG, "-y", *args], capture_output=True, text=True, errors="replace")
    if r.returncode:
        raise RuntimeError("FFmpeg: " + r.stderr[-800:])

def transcribe(client, video, work):
    ffmpeg("-i", video, "-vn", "-ac", "1", "-ar", "16000", "-b:a", "24k",
           "-f", "segment", "-segment_time", "1200", os.path.join(work, "audio_%03d.mp3"))
    segments = []
    for i, name in enumerate(sorted(f for f in os.listdir(work) if f.startswith("audio_"))):
        with open(os.path.join(work, name), "rb") as f:
            res = client.audio.transcriptions.create(model="whisper-1", file=f, response_format="verbose_json")
        segments += [(s.start + i * 1200, s.end + i * 1200, s.text.strip()) for s in (res.segments or [])]
    if not segments:
        raise RuntimeError(tr("У відео не знайдено мовлення.", "No speech detected in video."))
    return segments

def find_clips(client, segments, n, duration, language):
    blocks, cur = [], ""
    for s, e, text in segments:
        line = f"[{s:.1f}-{e:.1f}] {text}\n"
        if len(cur) + len(line) > 15000:
            blocks.append(cur)
            cur = ""
        cur += line
    blocks.append(cur)
    found = []
    for block in blocks:
        prompt = (f"Find up to {n} most viral moments, each {duration}. Times in seconds. "
                  f"Title & description in {language}. Return JSON: "
                  '{"clips":[{"start":0,"end":0,"title":"","description":"","score":0}]}, score 1-100.\n' + block)
        res = client.chat.completions.create(model="gpt-4o-mini", response_format={"type": "json_object"},
                                             messages=[{"role": "user", "content": prompt}])
        found += json.loads(res.choices[0].message.content).get("clips", [])
    total = segments[-1][1]
    good = []
    for c in sorted(found, key=lambda c: float(c.get("score", 0)), reverse=True):
        start, end = max(0.0, float(c["start"])), min(total, float(c["end"]))
        if 5 <= end - start <= 90 and all(end <= g["start"] or start >= g["end"] for g in good):
            good.append({**c, "start": start, "end": end})
    if not good:
        raise RuntimeError(tr("ШІ не знайшов підходящих моментів.", "AI could not find suitable clips."))
    return good[:n]

def srt_time(x):
    ms = int(round(x * 1000))
    return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}"

def render(video, clip, segments, srt, out, music_choice, music_vol):
    start, end = clip["start"], clip["end"]
    dur = end - start
    lines = [(max(0, s - start), min(dur, e - start), x) for s, e, x in segments if e > start and s < end]
    with open(srt, "w", encoding="utf-8") as f:
        f.write("\n".join(f"{i}\n{srt_time(s)} --> {srt_time(e)}\n{x.upper()}\n" for i, (s, e, x) in enumerate(lines, 1)))
    path = srt.replace("\\", "/").replace(":", "\\:")
    vf = ("[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=25:10[bg];"
          "[0:v]scale=1080:1920:force_original_aspect_ratio=decrease:force_divisible_by=2[fg];"
          f"[bg][fg]overlay=(W-w)/2:(H-h)/2,subtitles='{path}':force_style='FontName=Arial,FontSize=15,"
          "PrimaryColour=&H0000FFFF,Outline=2,Alignment=2,MarginV=65'[v]")

    if music_choice != t["music_opts"][0]:
        vol = music_vol / 100.0
        freq = "110" if "Action" in music_choice or "Енергійний" in music_choice else ("75" if "Драматична" in music_choice or "Dramatic" in music_choice else "220")
        af = f"aevalsrc=0.15*sin(2*PI*{freq}*t)+0.08*sin(2*PI*{int(freq)*1.5}*t):s=44100:d={dur}[bgm];[bgm]volume={vol}[bgmv];[0:a][bgmv]amix=inputs=2:duration=first[aout]"
        ffmpeg("-ss", str(start), "-t", str(dur), "-i", video, "-filter_complex", f"{vf};{af}",
               "-map", "[v]", "-map", "[aout]", "-c:v", "libx264", "-preset", "fast", "-crf", "23",
               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", out)
    else:
        ffmpeg("-ss", str(start), "-t", str(dur), "-i", video, "-filter_complex", vf,
               "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-preset", "fast", "-crf", "23",
               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", out)

def upload_youtube(path, title, desc, privacy):
    yt = build("youtube", "v3", credentials=st.session_state.yt_creds)
    body = {"snippet": {"title": title[:95], "description": desc + "\n\n#shorts", "categoryId": "24"},
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False}}
    res = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(path, mimetype="video/mp4", resumable=True)).execute()
    return f"https://youtube.com{res['id']}"

def upload_tiktok(path, token):
    size = os.path.getsize(path)
    chunk = size if size <= 64 * 1024**2 else 32 * 1024**2
    count = math.ceil(size / chunk)
    res = requests.post("https://tiktokapis.com", timeout=60,
                        headers={"Authorization": f"Bearer {token}"},
                        json={"source_info": {"source": "FILE_UPLOAD", "video_size": size,
                                              "chunk_size": chunk, "total_chunk_count": count}}).json()
    url = res.get("data", {}).get("upload_url")
    if not url:
        raise RuntimeError(f"TikTok: {res.get('error', res)}")
    with open(path, "rb") as f:
        for i in range(count):
            first = i * chunk
            data = f.read(chunk if i < count - 1 else size - first)
            r = requests.put(url, data=data, timeout=600, headers={
                "Content-Type": "video/mp4", "Content-Range": f"bytes {first}-{first+len(data)-1}/{size}"})
            if r.status_code not in (200, 201, 206):
                raise RuntimeError(f"TikTok: {r.text}")

with st.sidebar:
    st.markdown(f"### 👤 {st.session_state.user}")
    if st.button(t["out"], use_container_width=True):
        st.session_state.clear()
        st.rerun()

    st.divider()
    st.markdown(f"### {t['socials']}")

    st.markdown('<div class="social-box">', unsafe_allow_html=True)
    if "yt_creds" in st.session_state:
        st.markdown(f'<div class="status-ok">{t["yt_ok"]}</div>', unsafe_allow_html=True)
    else:
        if YT_CLIENT_ID and YT_CLIENT_SECRET:
            auth_url = (f"https://google.com{YT_CLIENT_ID}"
                        f"&redirect_uri={urllib.parse.quote(APP_URL)}&response_type=code"
                        f"&scope={urllib.parse.quote('https://googleapis.com')}"
                        f"&access_type=offline&state=youtube_oauth&prompt=consent")
            st.link_button(t["yt_connect"], auth_url, use_container_width=True)
        else:
            st.caption("⚙️ YouTube OAuth ще не налаштовано в Secrets")
    yt_priv = st.selectbox(tr("Доступ YouTube", "YouTube Visibility"), ["public", "private", "unlisted"], index=0)
    st.markdown('</div>', unsafe_allow_html=True)

    st.markdown('<div class="social-box">', unsafe_allow_html=True)
    if "tt_token" in st.session_state:
        st.markdown(f'<div class="status-ok">{t["tt_ok"]}</div>', unsafe_allow_html=True)
    else:
        if TT_CLIENT_KEY and TT_CLIENT_SECRET:
            tt_url = (f"https://tiktok.com{TT_CLIENT_KEY}"
                      f"&scope=video.upload&response_type=code&redirect_uri={urllib.parse.quote(APP_URL)}"
                      f"&state=tiktok_oauth")
            st.link_button(t["tt_connect"], tt_url, use_container_width=True)
        else:
            st.caption("⚙️ TikTok Login Kit ще не налаштовано в Secrets")
    st.markdown('</div>', unsafe_allow_html=True)

    auto_publish = st.toggle(t["auto_pub"], value=False)
    st.divider()

    openai_key = SERVER_OPENAI_KEY or st.text_input("OpenAI API Key", type="password")
    num = st.slider(t["num"], 1, 10, 3)
    duration = st.selectbox(t["dur"], t["durs"], index=1)
    sub_lang = st.selectbox(t["lang"], list(TEXTS), index=list(TEXTS).index(lang_ui))
    music_choice = st.selectbox(t["music"], t["music_opts"], index=0)
    music_vol = st.slider(t["music_vol"], 5, 40, 15) if music_choice != t["music_opts"][0] else 0

st.title("🎬 AutoShorts AI Studio")
st.write(t["tag"])

mode = st.radio(t["source"], [t["upload"], t["url_mode"]], horizontal=True)
uploaded, video_url = None, ""
if mode == t["upload"]:
    uploaded = st.file_uploader(t["drop"], type=["mp4", "mov", "mkv"])
else:
    video_url = st.text_input(t["url_ph"]).strip()

ready = (uploaded is not None) or (video_url.startswith("http"))

if st.button(t["start"], type="primary", disabled=not ready, use_container_width=True):
    if not openai_key:
        st.error(tr("Додайте OPENAI_API_KEY у налаштуваннях сервера.", "Add OPENAI_API_KEY in server secrets."))
    else:
        if "work" in st.session_state:
            shutil.rmtree(st.session_state.work, ignore_errors=True)
        work = st.session_state.work = tempfile.mkdtemp()
        st.session_state.clips = []
        bar = st.progress(5, t["a"])
        source = os.path.join(work, "source.mp4")
        try:
            if uploaded:
                source = os.path.join(work, "source" + os.path.splitext(uploaded.name)[1].lower())
                uploaded.seek(0)
                with open(source, "wb") as f:
                    shutil.copyfileobj(uploaded, f, 8 * 1024**2)
            else:
                with requests.get(video_url, stream=True, timeout=600) as r:
                    r.raise_for_status()
                    with open(source, "wb") as f:
                        shutil.copyfileobj(r.raw, f, 8 * 1024**2)

            client = OpenAI(api_key=openai_key)
            bar.progress(20, t["b"])
            segments = transcribe(client, source, work)
            bar.progress(55, t["c"])
            bar.progress(55, t["c"])
            clips = find_clips(client, segments, num, duration, "Ukrainian" if sub_lang == "Українська" else "English")

            for i, clip in enumerate(clips):
                bar.progress(60 + 38 * i // len(clips), f"{t['d']} {i+1}/{len(clips)}...")
                out = os.path.join(work, f"short_{i+1}.mp4")
                render(source, clip, segments, os.path.join(work, f"clip_{i}.srt"), out, music_choice, music_vol)
                clip_obj = {**clip, "path": out, "id": uuid.uuid4().hex}
                st.session_state.clips.append(clip_obj)

                if auto_publish:
                    if "yt_creds" in st.session_state:
                        upload_youtube(out, clip.get("title", "Short"), clip.get("description", ""), yt_priv)
                    if "tt_token" in st.session_state:
                        upload_tiktok(out, st.session_state.tt_token)

            bar.progress(100, t["done"])
        except Exception as e:
            st.error(f"❌ {e}")
        finally:
            if os.path.exists(source):
                os.remove(source)

clips = st.session_state.get("clips", [])
if clips:
    st.divider()
    st.header(t["clips"])
    cols = st.columns(3)
    for i, c in enumerate(clips):
        with cols[i % 3], st.container(border=True):
            st.video(c["path"])
            title = st.text_input("Title", c.get("title", ""), key="t" + c["id"])
            desc = st.text_area("Description", c.get("description", ""), key="d" + c["id"])
            if os.path.exists(c["path"]):
                with open(c["path"], "rb") as f:
                    st.download_button(t["save"], f, f"AutoShort_{i+1}.mp4", "video/mp4", key="s" + c["id"], use_container_width=True)
            if st.button(t["yt"], key="y" + c["id"], disabled="yt_creds" not in st.session_state, use_container_width=True):
                try:
                    st.success(upload_youtube(c["path"], title, desc, yt_priv))
                except Exception as e:
                    st.error(f"YouTube: {e}")
            if st.button(t["tt"], key="k" + c["id"], disabled="tt_token" not in st.session_state, use_container_width=True):
                try:
                    upload_tiktok(c["path"], st.session_state.tt_token)
                    st.success(t["done"])
                except Exception as e:
                    st.error(f"TikTok: {e}")
