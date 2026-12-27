import hashlib, hmac, json, math, os, secrets, shutil, sqlite3, subprocess, tempfile, uuid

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
except FileNotFoundError:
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
            if st.form_submit_button(tr("Створити акаунт", "Create account"), type="primary", use_container_width=True):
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
            if st.form_submit_button(tr("Увійти", "Sign in"), type="primary", use_container_width=True):
                found = check_login(email_in, pw_in)
                if found:
                    st.session_state.user = found
                    st.rerun()
                st.error(tr("Неправильний email або пароль.", "Wrong email or password."))
        if AUTH:
            st.button(t["google"], on_click=st.login, args=("google",), use_container_width=True)
            st.button(t["apple"], on_click=st.login, args=("apple",), use_container_width=True)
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

