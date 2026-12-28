import hashlib, hmac, json, math, os, re, secrets, shutil, sqlite3, subprocess, tempfile, urllib.parse, uuid

import imageio_ffmpeg
import requests
import streamlit as st
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from openai import OpenAI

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

st.markdown("""<style>
@import url('https://googleapis.com');
html, body, [class*="st-"]:not([data-testid="stIconMaterial"]) { font-family: 'Plus Jakarta Sans', sans-serif; }
.stApp { background: radial-gradient(circle at 15% 15%, #1E163B 0%, #0B0D14 45%, #07090E 100%); }
header[data-testid="stHeader"] { background: rgba(11, 13, 20, 0.8) !important; backdrop-filter: blur(12px); }
[data-testid="stSidebar"] { background: rgba(19, 23, 34, 0.88) !important; backdrop-filter: blur(16px); border-right: 1px solid rgba(255,255,255,0.08); }
.block-container { max-width: 1200px; padding-top: 2rem; }
.brand-badge { display: inline-block; padding: 6px 14px; border-radius: 99px; background: rgba(139, 92, 246, 0.15); border: 1px solid rgba(139, 92, 246, 0.4); color: #C4B5FD; font-size: 0.85rem; font-weight: 600; margin-bottom: 12px; }
.hero-h1 { font-size: 2.6rem; font-weight: 800; line-height: 1.15; background: linear-gradient(135deg, #FFFFFF 0%, #C4B5FD 50%, #38BDF8 100%); -webkit-background-clip: text; -webkit-text-fill-color: transparent; margin-bottom: 12px; }
.hero-p { font-size: 1.05rem; color: #94A3B8; line-height: 1.6; margin-bottom: 24px; }
.mockup-box { background: rgba(255,255,255,0.03); border: 1px solid rgba(255,255,255,0.08); border-radius: 24px; padding: 24px; margin-top: 10px; }
.mockup-row { display: flex; gap: 14px; justify-content: center; margin-top: 16px; }
.short-preview { width: 120px; height: 210px; border-radius: 16px; background: linear-gradient(180deg, #1E293B 0%, #0F172A 100%); border: 2px solid rgba(139, 92, 246, 0.5); position: relative; display: flex; flex-direction: column; justify-content: flex-end; padding: 12px; box-shadow: 0 10px 25px rgba(0,0,0,0.5); }
.short-tag { position: absolute; top: 10px; left: 10px; background: #EF4444; color: white; font-size: 0.65rem; font-weight: 800; padding: 2px 7px; border-radius: 6px; }
.short-cap { background: #FACC15; color: #000; font-weight: 800; font-size: 0.72rem; text-align: center; padding: 4px; border-radius: 6px; text-transform: uppercase; }
.acc-card { background: rgba(255, 255, 255, 0.04); border: 1px solid rgba(255, 255, 255, 0.09); border-radius: 14px; padding: 14px; margin-bottom: 10px; }
.badge-on { display: inline-block; padding: 3px 10px; border-radius: 99px; background: rgba(16, 185, 129, 0.15); color: #34D399; font-size: 0.8rem; font-weight: 600; }
.badge-off { display: inline-block; padding: 3px 10px; border-radius: 99px; background: rgba(148, 163, 184, 0.12); color: #94A3B8; font-size: 0.8rem; }
button[kind="primary"] { background: linear-gradient(90deg, #8B5CF6 0%, #EC4899 100%) !important; color: #FFFFFF !important; font-weight: 700 !important; border: none !important; border-radius: 12px !important; min-height: 48px !important; }
.stButton button, .stLinkButton a { border-radius: 12px !important; min-height: 44px !important; font-weight: 600 !important; }
[data-testid="stFileUploaderDropzone"] { border: 2px dashed rgba(139, 92, 246, 0.5) !important; border-radius: 18px !important; background: rgba(139, 92, 246, 0.05) !important; padding: 32px !important; }
#MainMenu, footer { visibility: hidden; }
</style>""", unsafe_allow_html=True)

TEXTS = {
    "Українська": dict(
        badge="⚡ AI Відео-Студія нового покоління",
        h1="Перетворюй довгі відео на вірусні Shorts та TikTok",
        sub="Завантаж фільм, стрім або встав посилання. ШІ сам знайде найкращі моменти, виріже формат 9:16, додасть субтитри, музику та опублікує у твої соцмережі.",
        g_btn="🔵 Продовжити з Google",
        a_btn="🍎 Продовжити з Apple",
        or_email="або через електронну пошту",
        out="Вийти з акаунту",
        socials="Підключені соцмережі",
        yt_btn="🔴 Підключити YouTube",
        yt_ok="Підключено",
        tt_btn="🎵 Підключити TikTok",
        tt_ok="Підключено",
        auto_pub="Автопублікація одразу після нарізки",
        tab_file="📁 Завантажити файл (до 1.5 ГБ)",
        tab_link="🔗 Посилання (YouTube / Google Диск — для файлів 2+ ГБ)",
        drop="Перетягни MP4, MOV або MKV сюди",
        link_lbl="Встав посилання на відео (YouTube або пряме посилання на файл з Google Диску)",
        link_hint="💡 Для фільмів розміром 1.8 – 10 ГБ використовуй саме вкладку «Посилання» — сервер завантажить файл напряму без перевантаження пам'яті.",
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
        s1="1/4: Отримую відео та стискаю аудіо...",
        s2="2/4: ШІ розпізнає мову та емоції...",
        s3="3/4: Обираю найцікавіші сцени...",
        s4="4/4: Монтую вертикальний ролик"
    ),
    "English": dict(
        badge="⚡ Next-Gen AI Video Studio",
        h1="Turn Long Videos into Viral Shorts & TikToks",
        sub="Upload a movie, stream, or paste a link. AI finds viral moments, crops to 9:16, adds captions, music, and auto-posts to your channels.",
        g_btn="🔵 Continue with Google",
        a_btn="🍎 Continue with Apple",
        or_email="or continue with email",
        out="Sign out",
        socials="Connected Channels",
        yt_btn="🔴 Connect YouTube",
        yt_ok="Connected",
        tt_btn="🎵 Connect TikTok",
        tt_ok="Connected",
        auto_pub="Auto-publish right after rendering",
        tab_file="📁 Upload File (up to 1.5 GB)",
        tab_link="🔗 Paste Link (YouTube / Google Drive — best for 2+ GB files)",
        drop="Drag & drop MP4, MOV, or MKV here",
        link_lbl="Paste YouTube URL or direct Google Drive file link",
        link_hint="💡 For heavy movies (1.8 – 10 GB), use the Link tab — the server downloads directly without browser memory limits.",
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
        s1="1/4: Fetching video & compressing audio...",
        s2="2/4: AI transcribing speech...",
        s3="3/4: Selecting best viral moments...",
        s4="4/4: Rendering vertical clip"
    )
}
def get_secret(key, default=""):
    try:
        return st.secrets.get(key, default)
    except Exception:
        return default

SERVER_OPENAI_KEY = get_secret("OPENAI_API_KEY")
GOOGLE_CLIENT_ID = get_secret("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = get_secret("GOOGLE_CLIENT_SECRET")
TT_CLIENT_KEY = get_secret("TIKTOK_CLIENT_KEY")
TT_CLIENT_SECRET = get_secret("TIKTOK_CLIENT_SECRET")
APP_URL = get_secret("APP_URL", "".join(["https://", "autoshorts-app-zxhuacuxkixht9vmuuyqh9", ".streamlit.app"])).rstrip("/")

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


lang_ui = st.sidebar.radio("🌐 Мова / Language", list(TEXTS), horizontal=True)
t = TEXTS[lang_ui]
uk = lang_ui == "Українська"
def tr(ua, en): return ua if uk else en

if "auth" in getattr(st, "secrets", {}) and getattr(st.user, "is_logged_in", False) and "user" not in st.session_state:
    st.session_state.user = st.user.get("name") or st.user.get("email") or "Google User"

if "user" not in st.session_state:
    col_left, col_right = st.columns([1.25, 1], gap="large")

    with col_left:
        st.markdown(f'<div class="brand-badge">{t["badge"]}</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="hero-h1">{t["h1"]}</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="hero-p">{t["sub"]}</div>', unsafe_allow_html=True)
        st.markdown("""<div class="mockup-box"><div style="color:#94A3B8;font-size:0.85rem;font-weight:600;text-align:center;">🎬 1 довге відео ➔ 3 вірусні Shorts (9:16)</div><div class="mockup-row"><div class="short-preview"><span class="short-tag">SHORTS</span><div class="short-cap">НЕЙМОВІРНИЙ МОМЕНТ!</div></div><div class="short-preview"><span class="short-tag">TIKTOK</span><div class="short-cap">ДИВИСЬ ДО КІНЦЯ 😱</div></div><div class="short-preview"><span class="short-tag">REELS</span><div class="short-cap">ЦЕ ЗМІНИЛО ВСЕ</div></div></div></div>""", unsafe_allow_html=True)

        with col_right:
        st.subheader(tr("Вхід у студію", "Sign in to Studio"))
        g_href = get_google_auth_url("google_login") if GOOGLE_CLIENT_ID else "#google"
        g_txt = tr("Продовжити з Google", "Continue with Google")
        a_txt = tr("Продовжити з Apple", "Continue with Apple")
        svg_ns = "".join(["http://", "www.w3", ".org/2000/svg"])

        st.markdown(f"""
        <a href="{g_href}" target="_top" style="display:flex;align-items:center;justify-content:center;gap:10px;background:#FFFFFF;color:#111827;padding:12px;border-radius:12px;text-decoration:none;font-weight:600;font-size:0.95rem;margin-bottom:10px;box-shadow:0 2px 10px rgba(0,0,0,0.25);">
            <svg xmlns="{svg_ns}" width="20" height="20" viewBox="0 0 48 48"><path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"/><path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"/><path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"/><path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"/></svg>
            <span>{g_txt}</span>
        </a>
        <a href="#apple" onclick="alert('Для активації входу через Apple ID додайте Apple Service ID у налаштуваннях сервера.'); return false;" style="display:flex;align-items:center;justify-content:center;gap:10px;background:#000000;color:#FFFFFF;border:1px solid #334155;padding:12px;border-radius:12px;text-decoration:none;font-weight:600;font-size:0.95rem;margin-bottom:14px;">
            <svg xmlns="{svg_ns}" width="20" height="20" viewBox="0 0 24 24" fill="white"><path d="M17.05 20.28c-.98.95-2.05.8-3.08.35-1.09-.46-2.09-.48-3.24 0-1.44.62-2.2.44-3.06-.35C2.79 15.25 3.51 7.59 9.05 7.31c1.35.07 2.29.74 3.08.8 1.18-.24 2.31-.93 3.57-.84 1.51.12 2.65.72 3.4 1.8-3.12 1.87-2.38 5.98.48 7.13-.57 1.5-1.31 2.99-2.54 4.09l.01-.01zM12.03 7.25c-.15-2.23 1.66-4.07 3.74-4.25.29 2.58-2.34 4.5-3.74 4.25z"/></svg>
            <span>{a_txt}</span>
        </a>
        """, unsafe_allow_html=True)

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
        url = f"https://google.com{gdrive_match.group(1)}"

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

def transcribe(client, video, work):
    ffmpeg("-i", video, "-vn", "-ac", "1", "-ar", "16000", "-b:a", "24k",
           "-f", "segment", "-segment_time", "1200", os.path.join(work, "audio_%03d.mp3"))
    segments = []
    for i, name in enumerate(sorted(f for f in os.listdir(work) if f.startswith("audio_"))):
        with open(os.path.join(work, name), "rb") as f:
            res = client.audio.transcriptions.create(model="whisper-1", file=f, response_format="verbose_json")
        segments += [(s.start + i * 1200, s.end + i * 1200, s.text.strip()) for s in (res.segments or [])]
    if not segments:
        raise RuntimeError(tr("У відео не знайдено мовлення.", "No speech found in video."))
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
        raise RuntimeError(tr("ШІ не знайшов підходящих уривків.", "AI could not find suitable clips."))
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
    st.markdown(f"### 👋 {st.session_state.user}")
    if st.button(t["out"], use_container_width=True):
        st.session_state.clear()

    st.divider()
    st.markdown(f"#### {t['socials']}")

    if "yt_creds" in st.session_state:
        st.markdown(f'<div class="acc-card"><b>YouTube</b> <span class="badge-on">● {t["yt_ok"]}</span></div>', unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="acc-card"><b>YouTube</b> <span class="badge-off">○ Не підключено</span></div>', unsafe_allow_html=True)
        if GOOGLE_CLIENT_ID:
            st.markdown(f'<a href="{get_google_auth_url("youtube_oauth")}" target="_top" style="display:block;text-align:center;background:#DC2626;color:#FFFFFF;padding:10px;border-radius:10px;text-decoration:none;font-weight:600;margin-bottom:8px;">{t["yt_btn"]}</a>', unsafe_allow_html=True)
    yt_priv = st.selectbox(tr("Доступ відео", "Visibility"), ["public", "private", "unlisted"], index=0)

    st.write("")

    if "tt_token" in st.session_state:
        st.markdown(f'<div class="acc-card"><b>TikTok</b> <span class="badge-on">● {t["tt_ok"]}</span></div>', unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="acc-card"><b>TikTok</b> <span class="badge-off">○ Не підключено</span></div>', unsafe_allow_html=True)
        tt_href = get_tiktok_auth_url() if TT_CLIENT_KEY else "".join(["https://", "www.tiktok", ".com/login"])
        st.markdown(f'<a href="{tt_href}" target="_top" style="display:block;text-align:center;background:#111827;color:#FFFFFF;border:1px solid #374151;padding:10px;border-radius:10px;text-decoration:none;font-weight:600;">{t["tt_btn"]}</a>', unsafe_allow_html=True)

    st.markdown('<div class="acc-card">', unsafe_allow_html=True)
    if "tt_token" in st.session_state:
        st.markdown(f'**TikTok** <span class="badge-on">● {t["tt_ok"]}</span>', unsafe_allow_html=True)
    else:
        st.markdown('**TikTok** <span class="badge-off">○ Не підключено</span>', unsafe_allow_html=True)
        if TT_CLIENT_KEY and TT_CLIENT_SECRET:
            tt_url = (f"https://tiktok.com{TT_CLIENT_KEY}"
                      f"&scope=video.upload&response_type=code&redirect_uri={urllib.parse.quote(APP_URL)}"
                      f"&state=tiktok_oauth")
            st.link_button(t["tt_btn"], tt_url, use_container_width=True)
        else:
            if st.button(t["tt_btn"], key="tt_setup_btn", use_container_width=True):
                st.info(tr("Додай TIKTOK_CLIENT_KEY та TIKTOK_CLIENT_SECRET у Secrets сервера, щоб кнопка перекидала на вхід у TikTok.", "Add TIKTOK_CLIENT_KEY and TIKTOK_CLIENT_SECRET in server Secrets."))
    st.markdown('</div>', unsafe_allow_html=True)

    auto_publish = st.toggle(t["auto_pub"], value=False)
    openai_key = SERVER_OPENAI_KEY or st.text_input("OpenAI API Key", type="password")

st.markdown(f'<div class="hero-h1" style="font-size:2.2rem;">🎬 AutoShorts AI Studio</div>', unsafe_allow_html=True)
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

music_vol = st.slider(t["vol"], 5, 40, 15) if music_choice != t["music_opts"][0] else 0
ready = (uploaded is not None) or (video_url.startswith("http"))

if st.button(t["start"], type="primary", disabled=not ready, use_container_width=True):
    if not openai_key:
        st.error(tr("Вкажіть OPENAI_API_KEY у налаштуваннях сервера (Secrets) або в бічній панелі.", "Please set OPENAI_API_KEY in Secrets or sidebar."))
    else:
        if "work" in st.session_state:
            shutil.rmtree(st.session_state.work, ignore_errors=True)
        work = st.session_state.work = tempfile.mkdtemp()
        st.session_state.clips = []
        bar = st.progress(5, t["s1"])
        source = os.path.join(work, "source.mp4")
        try:
            if uploaded:
                source = os.path.join(work, "source" + os.path.splitext(uploaded.name)[1].lower())
                uploaded.seek(0)
                with open(source, "wb") as f:
                    shutil.copyfileobj(uploaded, f, 8 * 1024**2)
            else:
                download_from_url(video_url, source)

            client = OpenAI(api_key=openai_key)
            bar.progress(25, t["s2"])
            segments = transcribe(client, source, work)
            bar.progress(55, t["s3"])
            clips = find_clips(client, segments, num, duration, "Ukrainian" if sub_lang == "Українська" else "English")

            for i, clip in enumerate(clips):
                bar.progress(60 + 38 * i // len(clips), f"{t['s4']} {i+1}/{len(clips)}...")
                out = os.path.join(work, f"short_{i+1}.mp4")
                render(source, clip, segments, os.path.join(work, f"clip_{i}.srt"), out, music_choice, music_vol)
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
