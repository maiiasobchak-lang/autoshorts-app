import hashlib, hmac, json, math, os, re, secrets, shutil, sqlite3, subprocess, tempfile, urllib.parse, uuid

import imageio_ffmpeg
import requests
import streamlit as st
from google import genai
from google.genai import types
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()

CONFIG = """[server]
maxUploadSize = 5120
maxMessageSize = 5120

[theme]
base = "dark"
primaryColor = "#8B5CF6"
backgroundColor = "#0B0D14"
secondaryBackgroundColor = "#131722"
textColor = "#F8FAFC"
"""
if not os.path.exists(".streamlit/config.toml"):
    os.makedirs(".streamlit", exist_ok=True)
    with open(".streamlit/config.toml", "w", encoding="utf-8") as f:
        f.write(CONFIG)

st.set_page_config(page_title="AutoShorts AI Studio", page_icon="⚡", layout="wide")

FONT_URL = "".join(["https://", "fonts.googleapis", ".com/css2?family=Plus+Jakarta+Sans:wght@400;600;700;800&display=swap"])
st.markdown(f"""<style>
@import url('{FONT_URL}');
html, body, [class*="st-"]:not([data-testid="stIconMaterial"]) {{ font-family: 'Plus Jakarta Sans', sans-serif; }}
.stApp {{ background: radial-gradient(circle at 15% 15%, #1E163B 0%, #0B0D14 45%, #07090E 100%); }}
header[data-testid="stHeader"] {{ background: rgba(11, 13, 20, 0.8) !important; backdrop-filter: blur(12px); }}
[data-testid="stSidebar"] {{ background: rgba(19, 23, 34, 0.88) !important; backdrop-filter: blur(16px); border-right: 1px solid rgba(255,255,255,0.08); }}
.block-container {{ max-width: 1200px; padding-top: 2rem; }}
.brand-badge {{ display: inline-block; padding: 6px 14px; border-radius: 99px; background: rgba(139, 92, 246, 0.15); border: 1px solid rgba(139, 92, 246, 0.4); color: #C4B5FD; font-size: 0.85rem; font-weight: 600; margin-bottom: 12px; }}
.hero-h1 {{ font-size: 2.6rem; font-weight: 800; line-height: 1.15; background: linear-gradient(135deg, #FFFFFF 0%, #C4B5FD 50%, #38BDF8 100%); -webkit-background-clip: text; -webkit-text-fill-color: transparent; margin-bottom: 12px; }}
.hero-p {{ font-size: 1.05rem; color: #94A3B8; line-height: 1.6; margin-bottom: 24px; }}
.mockup-box {{ background: rgba(255,255,255,0.03); border: 1px solid rgba(255,255,255,0.08); border-radius: 24px; padding: 24px; margin-top: 10px; }}
.mockup-row {{ display: flex; gap: 14px; justify-content: center; margin-top: 16px; }}
.short-preview {{ width: 120px; height: 210px; border-radius: 16px; background: linear-gradient(180deg, #1E293B 0%, #0F172A 100%); border: 2px solid rgba(139, 92, 246, 0.5); position: relative; display: flex; flex-direction: column; justify-content: flex-end; padding: 12px; box-shadow: 0 10px 25px rgba(0,0,0,0.5); }}
.short-tag {{ position: absolute; top: 10px; left: 10px; background: #EF4444; color: white; font-size: 0.65rem; font-weight: 800; padding: 2px 7px; border-radius: 6px; }}
.short-cap {{ background: #FACC15; color: #000; font-weight: 800; font-size: 0.72rem; text-align: center; padding: 4px; border-radius: 6px; text-transform: uppercase; }}
.acc-card {{ background: rgba(255, 255, 255, 0.04); border: 1px solid rgba(255, 255, 255, 0.09); border-radius: 14px; padding: 14px; margin-bottom: 10px; }}
.badge-on {{ display: inline-block; padding: 3px 10px; border-radius: 99px; background: rgba(16, 185, 129, 0.15); color: #34D399; font-size: 0.8rem; font-weight: 600; }}
.badge-off {{ display: inline-block; padding: 3px 10px; border-radius: 99px; background: rgba(148, 163, 184, 0.12); color: #94A3B8; font-size: 0.8rem; }}
button[kind="primary"] {{ background: linear-gradient(90deg, #8B5CF6 0%, #EC4899 100%) !important; color: #FFFFFF !important; font-weight: 700 !important; border: none !important; border-radius: 12px !important; min-height: 48px !important; }}
.stButton button, .stLinkButton a {{ border-radius: 12px !important; min-height: 46px !important; font-weight: 600 !important; }}
[data-testid="stFileUploaderDropzone"] {{ border: 2px dashed rgba(139, 92, 246, 0.5) !important; border-radius: 18px !important; background: rgba(139, 92, 246, 0.05) !important; padding: 32px !important; }}
#MainMenu, footer {{ visibility: hidden; }}
</style>""", unsafe_allow_html=True)

TEXTS = {
    "Українська": dict(
        badge="⚡ AI Відео-Студія нового покоління",
        h1="Перетворюй довгі відео на вірусні Shorts та TikTok",
        sub="Завантаж фільм, стрім або встав посилання. ШІ сам знайде найкращі моменти, виріже формат 9:16, додасть субтитри, музику та опублікує у твої соцмережі.",
        g_btn="Продовжити з Google",
        a_btn="Продовжити з Apple",
        out="Вийти з акаунту",
        socials="Підключені соцмережі",
        yt_btn="🔴 Підключити YouTube",
        yt_ok="Підключено",
        tt_btn="🎵 Підключити TikTok",
        tt_ok="Підключено",
        auto_pub="Автопублікація одразу після нарізки",
        tab_file="📁 Завантажити файл (до 800 МБ)",
        tab_link="🔗 Посилання (YouTube / Google Диск — для файлів 1–10 ГБ)",
        drop="Перетягни MP4, MOV або MKV сюди",
        link_lbl="Встав посилання на відео (YouTube або відкритий файл з Google Диску)",
        link_hint="💡 Якщо файл важчий за 800 МБ — завантаж його на Google Диск, відкрий доступ «Усі, хто має посилання» і встав сюди.",
        cfg_title="⚙️ Налаштування майбутніх кліпів",
        num="Кількість кліпів",
        dur="Тривалість кліпу",
        durs=["15–25 секунд", "25–45 секунд", "45–60 секунд"],
        lang="Мова субтитрів та заголовків",
        music="Фонова музика",
        music_opts=["Без музики", "Енергійний біт (Action)", "Напружена / Драма", "Спокійний Lo-Fi"],
        vol="Гучність музики (%)",
        start="✨ Створити кліпи зараз",
        clips="🔥 Готові вертикальні ролики (9:16)",
        save="⬇️ Скачати",
        yt_pub="📺 У YouTube",
        tt_pub="🎵 У TikTok",
        done="Готово!",
        s1="1/3: Отримую відео та стискаю аудіо...",
        s2="2/3: Gemini AI слухає відео та шукає топові сцени...",
        s3="3/3: Монтую вертикальний ролик"
    ),
    "English": dict(
        badge="⚡ Next-Gen AI Video Studio",
        h1="Turn Long Videos into Viral Shorts & TikToks",
        sub="Upload a movie, stream, or paste a link. AI finds viral moments, crops to 9:16, adds captions, music, and auto-posts to your channels.",
        g_btn="Continue with Google",
        a_btn="Continue with Apple",
        out="Sign out",
        socials="Connected Channels",
        yt_btn="🔴 Connect YouTube",
        yt_ok="Connected",
        tt_btn="🎵 Connect TikTok",
        tt_ok="Connected",
        auto_pub="Auto-publish right after rendering",
        tab_file="📁 Upload File (up to 800 MB)",
        tab_link="🔗 Paste Link (YouTube / Google Drive — for 1–10 GB files)",
        drop="Drag & drop MP4, MOV, or MKV here",
        link_lbl="Paste YouTube URL or public Google Drive file link",
        link_hint="💡 For files over 800 MB, upload to Google Drive (Anyone with the link) and paste the link here.",
        cfg_title="⚙️ Clip Generation Settings",
        num="Number of clips",
        dur="Clip duration",
        durs=["15–25 seconds", "25–45 seconds", "45–60 seconds"],
        lang="Subtitles & Titles Language",
        music="Background Music",
        music_opts=["No Music", "Energetic Beat (Action)", "Dramatic / Suspense", "Chill Lo-Fi"],
        vol="Music Volume (%)",
        start="✨ Generate Viral Clips",
        clips="🔥 Ready Vertical Clips (9:16)",
        save="⬇️ Download",
        yt_pub="📺 Post to YouTube",
        tt_pub="🎵 Post to TikTok",
        done="Done!",
        s1="1/3: Fetching video & compressing audio...",
        s2="2/3: Gemini AI transcribing & finding viral scenes...",
        s3="3/3: Rendering vertical clip"
    )
}
def get_secret(key, default=""):
    try:
        return st.secrets.get(key, default)
    except Exception:
        return default

SERVER_GEMINI_KEY = get_secret("GEMINI_API_KEY")
GOOGLE_CLIENT_SECRET = get_secret("GOOGLE_CLIENT_SECRET")
TT_CLIENT_KEY = get_secret("TIKTOK_CLIENT_KEY")
TT_CLIENT_SECRET = get_secret("TIKTOK_CLIENT_SECRET")

GOOGLE_CLIENT_ID = get_secret("GOOGLE_CLIENT_ID") or "".join(["947881914926-r511sjdeotsn6fn58vn9o4ha3355sd05", ".apps.googleusercontent", ".com"])
APP_URL = (get_secret("APP_URL") or "".join(["https://", "autoshorts-app-zxhuacuxkixht9vmuuyqh9", ".streamlit", ".app"])).rstrip("/")

G_API = "".join(["https://", "www.googleapis", ".com"])
SCOPES = [
    "openid",
    G_API + "/auth/userinfo.email",
    G_API + "/auth/userinfo.profile",
    G_API + "/auth/youtube.upload"
]

def get_google_auth_url(state_tag):
    p = {
        "client_id": GOOGLE_CLIENT_ID,
        "redirect_uri": APP_URL,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        "state": state_tag,
        "prompt": "consent"
    }
    base = "".join(["https://", "accounts.google", ".com/o/oauth2/v2/auth?"])
    return base + urllib.parse.urlencode(p)

def get_tiktok_auth_url():
    p = {
        "client_key": TT_CLIENT_KEY,
        "scope": "video.upload",
        "response_type": "code",
        "redirect_uri": APP_URL,
        "state": "tiktok_oauth"
    }
    base = "".join(["https://", "www.tiktok", ".com/v2/auth/authorize/?"])
    return base + urllib.parse.urlencode(p)

def db_accounts():
    db = sqlite3.connect("users.db")
    db.execute("CREATE TABLE IF NOT EXISTS accounts(email TEXT PRIMARY KEY, name TEXT, salt BLOB, hash BLOB)")
    return db

def hash_pw(pw, salt):
    return hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1)

def register(name, email, pw):
    salt = secrets.token_bytes(16)
    db = db_accounts()
    try:
        with db:
            db.execute("INSERT INTO accounts VALUES(?,?,?,?)", (email, name, salt, hash_pw(pw, salt)))
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        db.close()

def check_login(email, pw):
    db = db_accounts()
    row = db.execute("SELECT name, salt, hash FROM accounts WHERE email=?", (email,)).fetchone()
    db.close()
    if row and hmac.compare_digest(row[2], hash_pw(pw, row[1])):
        return row[0]

params = st.query_params
if "code" in params and "state" in params:
    code, state = params["code"], params["state"]
    if state in ("google_login", "youtube_oauth") and GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET:
        try:
            cfg = {"web": {
                "client_id": GOOGLE_CLIENT_ID,
                "client_secret": GOOGLE_CLIENT_SECRET,
                "auth_uri": "".join(["https://", "accounts.google", ".com/o/oauth2/auth"]),
                "token_uri": "".join(["https://", "oauth2.googleapis", ".com/token"])
            }}
            flow = Flow.from_client_config(cfg, scopes=SCOPES, redirect_uri=APP_URL)
            flow.fetch_token(code=code)
            creds = flow.credentials
            st.session_state.yt_creds = creds
            info_url = "".join(["https://", "www.googleapis", ".com/oauth2/v2/userinfo"])
            user_info = requests.get(info_url, headers={"Authorization": f"Bearer {creds.token}"}, timeout=15).json()
            st.session_state.user = user_info.get("name") or user_info.get("email") or "Google User"
            st.query_params.clear()
            st.rerun()
        except Exception as e:
            st.error(f"Помилка входу Google: {e}")
    elif state == "tiktok_oauth" and TT_CLIENT_KEY and TT_CLIENT_SECRET:
        try:
            tt_tok_url = "".join(["https://", "open.tiktokapis", ".com/v2/oauth/token/"])
            res = requests.post(tt_tok_url, data={
                "client_key": TT_CLIENT_KEY,
                "client_secret": TT_CLIENT_SECRET,
                "code": code,
                "grant_type": "authorization_code",
                "redirect_uri": APP_URL
            }, timeout=30).json()
            if "access_token" in res:
                st.session_state.tt_token = res["access_token"]
                st.query_params.clear()
                st.rerun()
        except Exception as e:
            st.error(f"Помилка входу TikTok: {e}")

top_l, top_r = st.columns([5, 1])
with top_r:
    lang_ui = st.selectbox("🌐", list(TEXTS), label_visibility="collapsed")
t = TEXTS[lang_ui]
uk = lang_ui == "Українська"
def tr(ua, en): return ua if uk else en

if "user" not in st.session_state:
    st.markdown("<style>[data-testid='stSidebar']{display:none;}</style>", unsafe_allow_html=True)
    col_left, col_right = st.columns([1.25, 1], gap="large")

    with col_left:
        st.markdown(f'<div class="brand-badge">{t["badge"]}</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="hero-h1">{t["h1"]}</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="hero-p">{t["sub"]}</div>', unsafe_allow_html=True)
        st.markdown("""<div class="mockup-box"><div style="color:#94A3B8;font-size:0.85rem;font-weight:600;text-align:center;">🎬 1 довге відео ➔ 3 вірусні Shorts (9:16)</div><div class="mockup-row"><div class="short-preview"><span class="short-tag">SHORTS</span><div class="short-cap">НЕЙМОВІРНИЙ МОМЕНТ!</div></div><div class="short-preview"><span class="short-tag">TIKTOK</span><div class="short-cap">ДИВИСЬ ДО КІНЦЯ 😱</div></div><div class="short-preview"><span class="short-tag">REELS</span><div class="short-cap">ЦЕ ЗМІНИЛО ВСЕ</div></div></div></div>""", unsafe_allow_html=True)

    with col_right:
        st.subheader(tr("Вхід у студію", "Sign in to Studio"))

        svg_ns = "".join(["http://", "www.w3", ".org/2000/svg"])
        st.markdown(f"""<style>
        .stLinkButton a {{
            background-color: #FFFFFF !important;
            color: #111827 !important;
            border: 1px solid #E5E7EB !important;
            padding-left: 38px !important;
            background-image: url("data:image/svg+xml,%3Csvg xmlns='{svg_ns}' viewBox='0 0 48 48'%3E%3Cpath fill='%23EA4335' d='M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z'/%3E%3Cpath fill='%234285F4' d='M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z'/%3E%3Cpath fill='%23FBBC05' d='M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z'/%3E%3Cpath fill='%2334A853' d='M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z'/%3E%3C/svg%3E") !important;
            background-repeat: no-repeat !important;
            background-position: 18px center !important;
            background-size: 20px 20px !important;
        }}
        div[data-testid="stVerticalBlock"] > div:has(button[kind="secondary"]) button {{
            background-color: #000000 !important;
            color: #FFFFFF !important;
            border: 1px solid #334155 !important;
            padding-left: 38px !important;
            background-image: url("data:image/svg+xml,%3Csvg xmlns='{svg_ns}' viewBox='0 0 24 24' fill='white'%3E%3Cpath d='M17.05 20.28c-.98.95-2.05.8-3.08.35-1.09-.46-2.09-.48-3.24 0-1.44.62-2.2.44-3.06-.35C2.79 15.25 3.51 7.59 9.05 7.31c1.35.07 2.29.74 3.08.8 1.18-.24 2.31-.93 3.57-.84 1.51.12 2.65.72 3.4 1.8-3.12 1.87-2.38 5.98.48 7.13-.57 1.5-1.31 2.99-2.54 4.09l.01-.01zM12.03 7.25c-.15-2.23 1.66-4.07 3.74-4.25.29 2.58-2.34 4.5-3.74 4.25z'/%3E%3C/svg%3E") !important;
            background-repeat: no-repeat !important;
            background-position: 18px center !important;
            background-size: 20px 20px !important;
        }}
        </style>""", unsafe_allow_html=True)

        if GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET:
            st.link_button(t["g_btn"], get_google_auth_url("google_login"), use_container_width=True)
        else:
            st.warning(tr("Додайте ключі Google у Secrets для входу.", "Add Google keys in Secrets to sign in."))

        apple_ready = "auth" in getattr(st, "secrets", {}) and "apple" in st.secrets.get("auth", {})
        if st.button(t["a_btn"], use_container_width=True):
            if apple_ready:
                st.login("apple")
            else:
                st.toast(tr("Для входу через Apple потрібен Apple Developer Service ID у Secrets", "Apple Sign-In requires Apple Service ID in Secrets"), icon="🍎")

        st.markdown(f'<div style="text-align:center;color:#64748B;margin:10px 0;font-size:0.85rem;">— {tr("або увійдіть за допомогою пошти", "or sign in with email")} —</div>', unsafe_allow_html=True)

        tab_in, tab_up = st.tabs([tr("Вхід", "Sign in"), tr("Реєстрація", "Sign up")])
        with tab_in, st.form("signin"):
            em = st.text_input("Email").strip().lower()
            pw = st.text_input(tr("Пароль", "Password"), type="password")
            if st.form_submit_button(tr("Увійти", "Sign in"), type="primary", use_container_width=True):
                u = check_login(em, pw)
                if u:
                    st.session_state.user = u
                    st.rerun()
                st.error(tr("Невірний email або пароль.", "Invalid email or password."))

        with tab_up, st.form("signup"):
            nm = st.text_input(tr("Ім'я", "Name")).strip()
            em2 = st.text_input("Email", key="r_em").strip().lower()
            pw1 = st.text_input(tr("Пароль (від 8 символів)", "Password (8+ chars)"), type="password", key="r_p1")
            pw2 = st.text_input(tr("Повторіть пароль", "Repeat password"), type="password", key="r_p2")
            if st.form_submit_button(tr("Створити акаунт", "Create Account"), type="primary", use_container_width=True):
                if not nm or "@" not in em2:
                    st.error(tr("Введіть ім'я та коректний email.", "Enter name and valid email."))
                elif len(pw1) < 8 or pw1 != pw2:
                    st.error(tr("Паролі не збігаються (мінімум 8 символів).", "Passwords must match (8+ chars)."))
                elif not register(nm, em2, pw1):
                    st.error(tr("Цей email вже зареєстровано.", "Email already registered."))
                else:
                    st.session_state.user = nm
                    st.rerun()
    st.stop()



def ffmpeg(*args):
    r = subprocess.run([FFMPEG, "-y", *args], capture_output=True, text=True, errors="replace")
    if r.returncode:
        raise RuntimeError("FFmpeg: " + r.stderr[-800:])

def download_from_url(url, dest_path):
    gdrive_match = re.search(r"drive\.google\.com/file/d/([a-zA-Z0-9_-]+)", url)
    if gdrive_match:
        url = "".join(["https://", "drive.google", ".com/uc?export=download&confirm=t&id="]) + gdrive_match.group(1)

    if "youtube.com" in url or "youtu.be" in url:
        cmd = ["yt-dlp", "-f", "bestvideo[ext=mp4][height<=1080]+bestaudio[ext=m4a]/best[ext=mp4]/best",
               "--merge-output-format", "mp4", "-o", dest_path, url]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"Помилка завантаження з YouTube: {r.stderr[-400:]}")
    else:
        with requests.get(url, stream=True, timeout=900) as r:
            r.raise_for_status()
            with open(dest_path, "wb") as f:
                shutil.copyfileobj(r.raw, f, 8 * 1024**2)

def analyze_with_gemini(api_key, video, work, n, duration, language):
    import base64
    audio_path = os.path.join(work, "audio.mp3")
    ffmpeg("-i", video, "-vn", "-ac", "1", "-ar", "16000", "-b:a", "16k", audio_path)
    with open(audio_path, "rb") as f:
        b64_audio = base64.b64encode(f.read()).decode("utf-8")

    prompt = (
        f"Listen to this audio track and find up to {n} most viral, emotional, or funny moments. "
        f"Each clip must be {duration} long. "
        f"Write title, description, and exact spoken subtitles in {language}. "
        'Return strictly valid JSON: {"clips":[{"start":12.5,"end":38.0,"title":"...","description":"...","subs":[{"s":12.5,"e":15.0,"t":"exact spoken phrase"}]}]}'
    )
    url = "".join(["https://", "generativelanguage.googleapis", ".com/v1beta/models/gemini-3.5-flash-lite:generateContent"])
    headers = {"Content-Type": "application/json", "x-goog-api-key": api_key.strip()}


    payload = {
        "contents": [{"parts": [{"inline_data": {"mime_type": "audio/mp3", "data": b64_audio}}, {"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"}
    }
    r = requests.post(url, headers=headers, json=payload, timeout=180)
    if r.status_code != 200:
        raise RuntimeError(f"Gemini ({r.status_code}): {r.text[:400]}")
    raw_text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
    parsed = json.loads(raw_text)
    clips = parsed if isinstance(parsed, list) else parsed.get("clips", [])
    if not clips:
        raise RuntimeError(tr("ШІ не знайшов підходящих уривків.", "AI could not find suitable clips."))
    return clips[:n]


def srt_time(x):
    ms = int(round(x * 1000))
    return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}"

def render(video, clip, srt, out, music_choice, music_vol):
    start, end = float(clip["start"]), float(clip["end"])
    dur = max(1.0, end - start)
    raw_subs = clip.get("subs") or []
    lines = []
    for x in raw_subs:
        if isinstance(x, dict):
            s_val = float(x.get("s", x.get("start", 0)))
            e_val = float(x.get("e", x.get("end", 0)))
            txt = str(x.get("t", x.get("text", ""))).strip()
            if txt and e_val > start and s_val < end:
                lines.append((max(0.0, s_val - start), min(dur, e_val - start), txt))

    if lines:
        with open(srt, "w", encoding="utf-8") as f:
            f.write("\n".join(f"{i}\n{srt_time(s)} --> {srt_time(e)}\n{x.upper()}\n" for i, (s, e, x) in enumerate(lines, 1)))
        path = srt.replace("\\", "/").replace(":", "\\:")
        sub_filter = f",subtitles='{path}':force_style='FontName=Arial,FontSize=15,PrimaryColour=&H0000FFFF,Outline=2,Alignment=2,MarginV=65'"
    else:
        sub_filter = ""

    vf = ("[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=25:10[bg];"
          "[0:v]scale=1080:1920:force_original_aspect_ratio=decrease:force_divisible_by=2[fg];"
          f"[bg][fg]overlay=(W-w)/2:(H-h)/2{sub_filter}[v]")

    no_music = t["music_opts"][0]
    if music_choice != no_music:
        vol = music_vol / 100.0
        freq = "110" if "Action" in music_choice or "Енергійний" in music_choice else ("75" if "Драма" in music_choice or "Dramatic" in music_choice else "220")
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
    return "".join(["https://", "youtube", ".com/shorts/"]) + res["id"]

def upload_tiktok(path, token):
    size = os.path.getsize(path)
    chunk = size if size <= 64 * 1024**2 else 32 * 1024**2
    count = math.ceil(size / chunk)
    tt_init = "".join(["https://", "open.tiktokapis", ".com/v2/post/publish/inbox/video/init/"])
    res = requests.post(tt_init, timeout=60,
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
    st.markdown(f"### 👋 {st.session_state.user}")
    if st.button(t["out"], use_container_width=True):
        st.session_state.clear()
        st.rerun()

    st.divider()
    st.markdown(f"#### {t['socials']}")

    if "yt_creds" in st.session_state:
        st.markdown(f'<div class="acc-card"><b>YouTube</b> <span class="badge-on">● {t["yt_ok"]}</span></div>', unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="acc-card"><b>YouTube</b> <span class="badge-off">○ Не підключено</span></div>', unsafe_allow_html=True)
        if GOOGLE_CLIENT_ID:
            st.link_button(t["yt_btn"], get_google_auth_url("youtube_oauth"), use_container_width=True)
    yt_priv = st.selectbox(tr("Доступ відео", "Visibility"), ["public", "private", "unlisted"], index=0)

    st.write("")

    if "tt_token" in st.session_state:
        st.markdown(f'<div class="acc-card"><b>TikTok</b> <span class="badge-on">● {t["tt_ok"]}</span></div>', unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="acc-card"><b>TikTok</b> <span class="badge-off">○ Не підключено</span></div>', unsafe_allow_html=True)
        tt_href = get_tiktok_auth_url() if TT_CLIENT_KEY else "".join(["https://", "www.tiktok", ".com/login"])
        st.link_button(t["tt_btn"], tt_href, use_container_width=True)

    st.write("")
    auto_publish = st.toggle(t["auto_pub"], value=False)
    gemini_key = SERVER_GEMINI_KEY or st.text_input("Gemini API Key (Free)", type="password")

st.markdown('<div class="hero-h1" style="font-size:2.2rem;">🎬 AutoShorts AI Studio</div>', unsafe_allow_html=True)
st.markdown(f'<div class="hero-p" style="margin-bottom:16px;">{t["sub"]}</div>', unsafe_allow_html=True)

tab_f, tab_u = st.tabs([t["tab_file"], t["tab_link"]])
uploaded, video_url = None, ""

with tab_f:
    uploaded = st.file_uploader(t["drop"], type=["mp4", "mov", "mkv"])
with tab_u:
    video_url = st.text_input(t["link_lbl"], placeholder="https://youtube.com... або https://google.com...").strip()
    st.caption(t["link_hint"])

st.markdown(f"#### {t['cfg_title']}")
s_col1, s_col2, s_col3, s_col4 = st.columns(4)
with s_col1:
    num = st.slider(t["num"], 1, 10, 3)
with s_col2:
    duration = st.selectbox(t["dur"], t["durs"], index=1)
with s_col3:
    sub_lang = st.selectbox(t["lang"], list(TEXTS), index=list(TEXTS).index(lang_ui))
with s_col4:
    music_choice = st.selectbox(t["music"], t["music_opts"], index=0)

no_music = t["music_opts"][0]
music_vol = st.slider(t["vol"], 5, 40, 15) if music_choice != no_music else 0
ready = (uploaded is not None) or (video_url.startswith("http"))

if st.button(t["start"], type="primary", disabled=not ready, use_container_width=True):
    if not gemini_key:
        st.error(tr("Вкажіть безкоштовний GEMINI_API_KEY у Secrets або в бічній панелі.", "Please enter free GEMINI_API_KEY in Secrets or sidebar."))
    else:
        if "work" in st.session_state:
            shutil.rmtree(st.session_state.work, ignore_errors=True)
        work = st.session_state.work = tempfile.mkdtemp()
        st.session_state.clips = []
        bar = st.progress(10, t["s1"])
        source = os.path.join(work, "source.mp4")
        try:
            if uploaded:
                ext = os.path.splitext(uploaded.name)[1].lower()
                source = os.path.join(work, "source" + ext)
                uploaded.seek(0)
                with open(source, "wb") as f:
                    shutil.copyfileobj(uploaded, f, 8 * 1024**2)
            else:
                download_from_url(video_url, source)

            bar.progress(35, t["s2"])
            clips = analyze_with_gemini(gemini_key, source, work, num, duration, "Ukrainian" if sub_lang == "Українська" else "English")

            for i, clip in enumerate(clips):
                bar.progress(60 + 38 * i // len(clips), f"{t['s3']} {i+1}/{len(clips)}...")
                out = os.path.join(work, f"short_{i+1}.mp4")
                render(source, clip, os.path.join(work, f"clip_{i}.srt"), out, music_choice, music_vol)
                st.session_state.clips.append({**clip, "path": out, "id": uuid.uuid4().hex})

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
    st.markdown(f"### {t['clips']}")
    cols = st.columns(3)
    for i, c in enumerate(clips):
        with cols[i % 3], st.container(border=True):
            st.video(c["path"])
            title = st.text_input("Title", c.get("title", ""), key="t" + c["id"])
            desc = st.text_area("Description", c.get("description", ""), key="d" + c["id"])
            b1, b2, b3 = st.columns(3)
            with b1:
                if os.path.exists(c["path"]):
                    with open(c["path"], "rb") as f:
                        st.download_button(t["save"], f, f"AutoShort_{i+1}.mp4", "video/mp4", key="s" + c["id"], use_container_width=True)
            with b2:
                if st.button(t["yt_pub"], key="y" + c["id"], disabled="yt_creds" not in st.session_state, use_container_width=True):
                    try:
                        st.success(upload_youtube(c["path"], title, desc, yt_priv))
                    except Exception as e:
                        st.error(f"YouTube: {e}")
            with b3:
                if st.button(t["tt_pub"], key="k" + c["id"], disabled="tt_token" not in st.session_state, use_container_width=True):
                    try:
                        upload_tiktok(c["path"], st.session_state.tt_token)
                        st.success(t["done"])
                    except Exception as e:
                        st.error(f"TikTok: {e}")
