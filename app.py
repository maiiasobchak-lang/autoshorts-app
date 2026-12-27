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
        raise RuntimeError(tr("У відео не знайдено мовлення", "No speech found in video"))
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
    if not good:
        raise RuntimeError(tr("ШІ не знайшов підходящих уривків у цьому відео.", "AI could not find suitable clips."))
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
                                                   ["https://googleapis.com"])
        st.session_state.yt_creds = flow.run_local_server(port=0)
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
        yt_file = st.file_uploader(t["secrets"], type=["json"])
        privacy = ["public", "private", "unlisted"][t["privs"].index(st.selectbox(t["priv"], t["privs"]))]
    with st.expander("TikTok"):
        tt_token = st.text_input("TikTok Access Token", type="password")

st.title("AutoShorts AI Studio")
st.write(t["tag"])

uploaded, local_path = None, ""
modes = [t["upload"]] + ([t["local"]] if ALLOW_LOCAL else [])
mode = st.radio(t["source"], modes, horizontal=True)
if mode == t["upload"]:
    uploaded = st.file_uploader(t["drop"], type=["mp4", "mov", "mkv"])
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
                    shutil.copyfileobj(uploaded, f, 8 * 1024**2)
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
            if os.path.exists(c["path"]):
                with open(c["path"], "rb") as f:
                    st.download_button(t["save"], f, f"AutoShort_{i+1}.mp4", "video/mp4", key="s" + c["id"])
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


