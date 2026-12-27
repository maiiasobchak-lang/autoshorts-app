iimport hashlib, hmac, json, os, secrets, shutil, sqlite3, subprocess, tempfile, uuid

import imageio_ffmpeg
import requests
import streamlit as st
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from openai import OpenAI

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
MAX_MB = 5120  # 5 ГБ
EXTS = (".mp4", ".mov", ".mkv")

CONFIG = """[server]
maxUploadSize = 5120

[theme]
base = "dark"
primaryColor = "#FFD23F"
backgroundColor = "#14171F"
secondaryBackgroundColor = "#1E2330"
textColor = "#F2F0EA"
"""
if not os.path.exists(".streamlit/config.toml"):
    os.makedirs(".streamlit", exist_ok=True)
    with open(".streamlit/config.toml", "w", encoding="utf-8") as f:
        f.write(CONFIG)

st.set_page_config(page_title="AutoShorts AI Studio", page_icon="🎬", layout="wide")
st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Golos+Text:wght@400;600&family=Unbounded:wght@600;800&display=swap');
html, body, [class*="st-"]:not([data-testid="stIconMaterial"]) { font-family: 'Golos Text', sans-serif; }
h1, h2, h3 { font-family: 'Unbounded', sans-serif !important; letter-spacing: -.02em; }
button[kind="primary"], button[data-testid="stBaseButton-primary"] { color:#14171F !important; font-weight:600; }
[data-testid="stFileUploaderDropzone"] { border:2px dashed #FFD23F; padding:32px; }
.phone { width:210px; aspect-ratio:9/16; margin:auto; border:6px solid #2C3345; border-radius:28px;
  background:linear-gradient(160deg,#34405e,#1E2330); display:flex; align-items:flex-end; justify-content:center; padding:0 12px 48px; }
.phone span { font:800 17px 'Unbounded',sans-serif; color:#FFD23F; text-align:center; text-shadow:2px 2px 0 #000; }
.block-container { max-width:1150px; padding-top:3.5rem; }
[data-testid="stSidebar"] { border-right:1px solid #2C3345; }
[data-testid="stForm"] { background:#1E2330; border:1px solid #2C3345; border-radius:20px; padding:24px; }
.stButton button, .stFormSubmitButton button { border-radius:999px; min-height:46px; }
.timeline { display:flex; gap:4px; height:54px; margin:28px 0 14px; }
.timeline i { background:repeating-linear-gradient(90deg,#2C3345 0 6px,#242a3a 6px 12px); border-radius:6px; }
.timeline b { background:#FFD23F; border-radius:6px; box-shadow:0 0 18px #ffd23f66; }
.frames { display:flex; gap:18px; }
.frames div { width:92px; aspect-ratio:9/16; border:3px solid #FFD23F; border-radius:14px; background:#242a3a;
  display:flex; align-items:flex-end; justify-content:center; padding-bottom:18px; font:800 11px 'Unbounded',sans-serif; color:#FFD23F; }
</style>""", unsafe_allow_html=True)

TEXTS = {
    "Українська": dict(
        tag="Довге відео на вході, готові вертикальні кліпи на виході",
        sub="Увійдіть, щоб почати. Перший вхід створює ваш акаунт.",
        google="Продовжити з Google", apple="Продовжити з Apple (iCloud)", out="Вийти",
        source="Відео", upload="Завантажити файл", local="Файл на цьому комп’ютері", path="Повний шлях до відео",
        drop="MP4, MOV або MKV, до 5 ГБ", num="Кількість кліпів", dur="Тривалість кліпу",
        durs=["15–25 секунд", "25–45 секунд", "45–60 секунд"], lang="Мова субтитрів та описів",
        start="Створити кліпи", key="Додайте OpenAI API Key у бічній панелі.",
        secrets="Файл client_secrets.json (YouTube)", priv="Доступ до відео",
        privs=["Для всіх", "Приватне", "За посиланням"], clips="Готові кліпи", save="Зберегти",
        yt="Опублікувати в YouTube", tt="Надіслати в чернетки TikTok", done="Готово",
        a="Витягую звук", b="Розпізнаю мову", c="Шукаю найкращі моменти", d="Рендерю кліп"),
    "English": dict(
        tag="Long video in, ready vertical clips out",
        sub="Sign in to start. Your first sign-in creates your account.",
        google="Continue with Google", apple="Continue with Apple (iCloud)", out="Sign out",
        source="Video", upload="Upload a file", local="File on this computer", path="Full path to the video",
        drop="MP4, MOV or MKV, up to 5 GB", num="Number of clips", dur="Clip duration",
        durs=["15–25 seconds", "25–45 seconds", "45–60 seconds"], lang="Subtitles and metadata language",
        start="Create clips", key="Add your OpenAI API key in the sidebar.",
        secrets="client_secrets.json (YouTube)", priv="Video visibility",
        privs=["Public", "Private", "Unlisted"], clips="Ready clips", save="Save",
        yt="Publish to YouTube", tt="Send to TikTok drafts", done="Done",
        a="Extracting audio", b="Transcribing", c="Finding the best moments", d="Rendering clip"),
}

# ---------- Вхід і реєстрація ----------
def save_user():
    with sqlite3.connect("users.db") as db:
        db.execute("""CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, email TEXT, name TEXT,
            created TEXT DEFAULT CURRENT_TIMESTAMP, last_login TEXT)""")
        uid = f"{st.user.get('iss')}|{st.user.get('sub')}"
        db.execute("""INSERT INTO users(id,email,name,last_login) VALUES(?,?,?,CURRENT_TIMESTAMP)
            ON CONFLICT(id) DO UPDATE SET last_login=CURRENT_TIMESTAMP""",
                   (uid, st.user.get("email"), st.user.get("name")))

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

lang_ui = st.sidebar.radio("Мова / Language", list(TEXTS), horizontal=True)
t = TEXTS[lang_ui]

try:
    AUTH = "auth" in st.secrets
    ALLOW_LOCAL = st.secrets.get("allow_local_path", False)
except FileNotFoundError:  # secrets.toml ще не створено: локальний тестовий режим
    AUTH, ALLOW_LOCAL = False, True

uk = lang_ui == "Українська"
def tr(ua, en):
    return ua if uk else en

if AUTH and st.user.is_logged_in and "user" not in st.session_state:
    save_user()
    st.session_state.user = st.user.get("name") or st.user.get("email") or "Apple ID"

if "user" not in st.session_state:
    left, right = st.columns([1.25, 1], gap="large")
    with left:
        st.title("AutoShorts AI Studio")
        st.subheader(t["tag"])
        st.markdown('<div class="timeline"><i style="flex:3"></i><b style="flex:1"></b><i style="flex:2"></i>'
                    '<b style="flex:1.3"></b><i style="flex:4"></i><b style="flex:.9"></b><i style="flex:1"></i></div>'
                    '<div class="frames"><div>ОСЬ ЦЕ!</div><div>ВАУ!</div><div>ФІНАЛ</div></div>', unsafe_allow_html=True)
    with right:
        signup, signin = st.tabs([tr("Реєстрація", "Sign up"), tr("Вхід", "Sign in")])
        with signup, st.form("signup"):
            name = st.text_input(tr("Ім’я", "Name")).strip()
            email = st.text_input("Email").strip().lower()
            pw = st.text_input(tr("Пароль (від 8 символів)", "Password (8+ characters)"), type="password")
            pw2 = st.text_input(tr("Повторіть пароль", "Repeat password"), type="password")
            if st.form_submit_button(tr("Створити акаунт", "Create account"), type="primary", width="stretch"):
                if not name or "@" not in email or "." not in email.split("@")[-1]:
                    st.error(tr("Вкажіть ім’я та правильний email.", "Enter your name and a valid email."))
                elif len(pw) < 8 or pw != pw2:
                    st.error(tr("Пароль має бути від 8 символів і збігатися.", "Passwords must match and have 8+ characters."))
                elif not register(name, email, pw):
                    st.error(tr("Такий email уже є. Відкрийте «Вхід».", "This email is registered. Open “Sign in”."))
                else:
                    st.session_state.user = name
                    st.rerun()
        with signin, st.form("signin"):
            email_in = st.text_input("Email", key="li_email").strip().lower()
            pw_in = st.text_input(tr("Пароль", "Password"), type="password", key="li_pw")
            if st.form_submit_button(tr("Увійти", "Sign in"), type="primary", width="stretch"):
                found = check_login(email_in, pw_in)
                if found:
                    st.session_state.user = found
                    st.rerun()
                st.error(tr("Неправильний email або пароль.", "Wrong email or password."))
        if AUTH:
            st.button(t["google"], on_click=st.login, args=("google",), width="stretch")
            st.button(t["apple"], on_click=st.login, args=("apple",), width="stretch")
    st.stop()

# ---------- Обробка відео ----------
def ffmpeg(*args):
    r = subprocess.run([FFMPEG, "-y", *args], capture_output=True, text=True, errors="replace")
    if r.returncode:
        raise RuntimeError("FFmpeg: " + r.stderr[-800:])

def transcribe(client, video, work):
    """Аудіо ріжеться по 20 хв, щоб не перевищити ліміт Whisper у 25 МБ."""
    ffmpeg("-i", video, "-vn", "-ac", "1", "-ar", "16000", "-b:a", "24k",
           "-f", "segment", "-segment_time", "1200", os.path.join(work, "audio_%03d.mp3"))
    segments = []
    for i, name in enumerate(sorted(f for f in os.listdir(work) if f.startswith("audio_"))):
        with open(os.path.join(work, name), "rb") as f:
            res = client.audio.transcriptions.create(model="whisper-1", file=f, response_format="verbose_json")
        segments += [(s.start + i * 1200, s.end + i * 1200, s.text.strip()) for s in res.segments or []]
    if not segments:
        raise RuntimeError("У відео не знайдено мовлення / No speech found")
    return segments

def find_clips(client, segments, n, duration, language):
    """Переглядає весь транскрипт частинами, а не лише його початок."""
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
        prompt = (f"Find up to {n} most viral self-contained moments, each {duration}. Times are in seconds. "
                  f"Title and description in {language}. Return JSON: "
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
    return good[:n]

def srt_time(x):
    ms = int(round(x * 1000))
    return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}"

def render(video, clip, segments, srt, out):
    start, end = clip["start"], clip["end"]
    lines = [(max(0, s - start), min(end - start, e - start), x) for s, e, x in segments if e > start and s < end]
    with open(srt, "w", encoding="utf-8") as f:
        f.write("\n".join(f"{i}\n{srt_time(s)} --> {srt_time(e)}\n{x.upper()}\n" for i, (s, e, x) in enumerate(lines, 1)))
    path = srt.replace("\\", "/").replace(":", "\\:")
    vf = ("[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=25:10[bg];"
          "[0:v]scale=1080:1920:force_original_aspect_ratio=decrease:force_divisible_by=2[fg];"
          f"[bg][fg]overlay=(W-w)/2:(H-h)/2,subtitles='{path}':force_style='FontName=Arial,FontSize=14,"
          "PrimaryColour=&H0000FFFF,Outline=2,Alignment=2,MarginV=55'[v]")
    ffmpeg("-ss", str(start), "-t", str(end - start), "-i", video, "-filter_complex", vf,
           "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-preset", "fast", "-crf", "23",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", out)

# ---------- Публікація ----------
def upload_youtube(path, title, desc, secrets_bytes, privacy):
    if "yt_creds" not in st.session_state:
        flow = InstalledAppFlow.from_client_config(json.loads(secrets_bytes),
                                                   ["https://www.googleapis.com/auth/youtube.upload"])
        st.session_state.yt_creds = flow.run_local_server(port=0)
    yt = build("youtube", "v3", credentials=st.session_state.yt_creds)
    body = {"snippet": {"title": title[:95], "description": desc + "\n\n#shorts", "categoryId": "24"},
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False}}
    res = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(path, mimetype="video/mp4", resumable=True)).execute()
    return f"https://youtube.com/shorts/{res['id']}"

def upload_tiktok(path, token):
    size = os.path.getsize(path)
    chunk = size if size <= 64 * 1024**2 else 32 * 1024**2
    count = size // chunk
    res = requests.post("https://open.tiktokapis.com/v2/post/publish/inbox/video/init/", timeout=60,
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

# ---------- Інтерфейс ----------
with st.sidebar:
    st.write(f"**{st.session_state.user}**")
    if st.button(t["out"]):
        st.session_state.clear()
        if AUTH and st.user.is_logged_in:
            st.logout()
        st.rerun()
    st.divider()
    openai_key = st.text_input("OpenAI API Key", type="password")
    num = st.slider(t["num"], 1, 10, 3)
    duration = st.selectbox(t["dur"], t["durs"], index=1)
    sub_lang = st.selectbox(t["lang"], list(TEXTS), index=list(TEXTS).index(lang_ui))
    with st.expander("YouTube"):
        yt_file = st.file_uploader(t["secrets"], type=["json"], max_upload_size=1)
        privacy = ["public", "private", "unlisted"][t["privs"].index(st.selectbox(t["priv"], t["privs"]))]
    with st.expander("TikTok"):
        tt_token = st.text_input("TikTok Access Token", type="password")

st.title("AutoShorts AI Studio")
st.write(t["tag"])

uploaded, local_path = None, ""
modes = [t["upload"]] + ([t["local"]] if ALLOW_LOCAL else [])
mode = st.radio(t["source"], modes, horizontal=True)
if mode == t["upload"]:
    uploaded = st.file_uploader(t["drop"], type=["mp4", "mov", "mkv"], max_upload_size=MAX_MB)
else:
    local_path = st.text_input(t["path"]).strip().strip("'\"")

ready = uploaded is not None or (os.path.isfile(local_path) and local_path.lower().endswith(EXTS))
if ready:
    size = uploaded.size if uploaded else os.path.getsize(local_path)
    st.caption(f"{uploaded.name if uploaded else os.path.basename(local_path)}, {size / 1024**3:.2f} GB")

if st.button(t["start"], type="primary", disabled=not ready):
    if not openai_key:
        st.error(t["key"])
    else:
        if "work" in st.session_state:
            shutil.rmtree(st.session_state.work, ignore_errors=True)
        work = st.session_state.work = tempfile.mkdtemp()
        st.session_state.clips = []
        bar = st.progress(5, t["a"])
        source = local_path
        try:
            if uploaded:
                source = os.path.join(work, "source" + os.path.splitext(uploaded.name)[1].lower())
                uploaded.seek(0)
                with open(source, "wb") as f:
                    shutil.copyfileobj(uploaded, f, 8 * 1024**2)  # частинами, без другої копії в пам’яті
            client = OpenAI(api_key=openai_key)
            bar.progress(15, t["b"])
            segments = transcribe(client, source, work)
            bar.progress(55, t["c"])
            clips = find_clips(client, segments, num, duration,
                               "Ukrainian" if sub_lang == "Українська" else "English")
            for i, clip in enumerate(clips):
                bar.progress(60 + 39 * i // len(clips), f"{t['d']} {i+1}/{len(clips)}")
                out = os.path.join(work, f"short_{i+1}.mp4")
                render(source, clip, segments, os.path.join(work, f"clip_{i}.srt"), out)
                st.session_state.clips.append({**clip, "path": out, "id": uuid.uuid4().hex})
            bar.progress(100, t["done"])
        except Exception as e:
            st.error(str(e))
        finally:
            if uploaded and os.path.exists(source):
                os.remove(source)

clips = st.session_state.get("clips", [])
if clips:
    st.header(t["clips"])
    cols = st.columns(3)
    for i, c in enumerate(clips):
        with cols[i % 3], st.container(border=True):
            st.video(c["path"])
            title = st.text_input("Title", c.get("title", ""), key="t" + c["id"])
            desc = st.text_area("Description", c.get("description", ""), key="d" + c["id"])
            with open(c["path"], "rb") as f:
                st.download_button(t["save"], f.read(), f"AutoShort_{i+1}.mp4", "video/mp4", key="s" + c["id"])
            if st.button(t["yt"], key="y" + c["id"], disabled=not yt_file):
                try:
                    st.success(upload_youtube(c["path"], title, desc, yt_file.getvalue(), privacy))
                except Exception as e:
                    st.error(f"YouTube: {e}")
            if st.button(t["tt"], key="k" + c["id"], disabled=not tt_token):
                try:
                    upload_tiktok(c["path"], tt_token)
                    st.success(t["done"])
                except Exception as e:
                    st.error(str(e))
