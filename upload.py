"""Uploads every video folder in queue/ to the platforms that are set up.
Each folder holds: video.mp4, cover.jpg (optional), captions.srt (optional) and post.json.
Results are saved in status.json in the same folder, so nothing is uploaded twice.
A platform is skipped until its secrets are set, so connecting a new account later
uploads every queued video that hasn't gone to that account yet."""
import glob, json, os, subprocess, sys, time

def load(p, d=None):
    try: return json.load(open(p, encoding="utf-8"))
    except Exception: return d

def mask(v):
    if v: print(f"::add-mask::{v}")

def save_secret(name, value):
    """Stores a rotated token back in the repo secrets (needs the GH_PAT secret)."""
    if not os.environ.get("GH_PAT") or not value: return False
    r = subprocess.run(["gh", "secret", "set", name, "-R", os.environ["REPO"]], input=value, text=True,
                       capture_output=True, env={**os.environ, "GH_TOKEN": os.environ["GH_PAT"]})
    print(f"secret {name}:", "updated" if r.returncode == 0 else f"NOT updated ({r.stderr.strip()[:200]})")
    return r.returncode == 0

# ---------------- YouTube ----------------
def youtube(folder, post):
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    creds = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"], token_uri="https://oauth2.googleapis.com/token",
                        client_id=os.environ["YT_CLIENT_ID"], client_secret=os.environ["YT_CLIENT_SECRET"])
    creds.refresh(Request())
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    p = post["youtube"]
    from story_tags import build as story_tags
    title, description, tags = story_tags(p); print("title:", title); print("tags:", ", ".join(tags))
    body = {"snippet": {"title": title, "description": description, "tags": tags,
                        "categoryId": p.get("categoryId", "27"), "defaultLanguage": "en"},
            "status": {"privacyStatus": p.get("privacy", "public"), "selfDeclaredMadeForKids": False}}
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(os.path.join(folder, "video.mp4"), chunksize=-1, resumable=True, mimetype="video/mp4"))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    vid = resp["id"]; out = {"id": vid, "url": f"https://youtube.com/shorts/{vid}", "privacy": resp["status"]["privacyStatus"]}
    print("YouTube uploaded:", out["url"], "privacy:", out["privacy"])
    cover = os.path.join(folder, "cover.jpg")
    if os.path.exists(cover):
        try: yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(cover, mimetype="image/jpeg")).execute(); out["thumbnail"] = "set"
        except Exception as e: out["thumbnail"] = f"skipped: {e}"[:300]; print("thumbnail:", out["thumbnail"])
    srt = os.path.join(folder, "captions.srt")
    if os.path.exists(srt):
        try:
            yt.captions().insert(part="snippet", body={"snippet": {"videoId": vid, "language": "en", "name": "English"}},
                                 media_body=MediaFileUpload(srt, mimetype="application/octet-stream")).execute(); out["captions"] = "added"
        except Exception as e: out["captions"] = f"skipped: {e}"[:300]; print("captions:", out["captions"])
    return out

# ---------------- Instagram (Reels) ----------------
# Older apps ("API setup with Instagram login") get tokens starting with "IG" and use graph.instagram.com.
# New apps ("API setup with Unified login") get tokens for graph.facebook.com.
def ig_host():
    return "graph.instagram.com" if os.environ["IG_ACCESS_TOKEN"].startswith("IG") else "graph.facebook.com"
IG = None
_ig_token = None

def ig_token():
    """Long-lived Instagram tokens last 60 days; refreshing once a run keeps them alive."""
    global _ig_token
    if _ig_token: return _ig_token
    import requests
    tok = os.environ["IG_ACCESS_TOKEN"]
    if ig_host() != "graph.instagram.com":
        _ig_token = tok; return tok  # Unified login tokens are managed in the Meta App Dashboard
    try:
        r = requests.get("https://graph.instagram.com/refresh_access_token",
                         params={"grant_type": "ig_refresh_token", "access_token": tok}, timeout=30).json()
        if r.get("access_token"):
            mask(r["access_token"])
            if r["access_token"] != tok: save_secret("IG_ACCESS_TOKEN", r["access_token"])
            tok = r["access_token"]; print("Instagram token refreshed")
        else: print("Instagram token not refreshed:", r.get("error", {}).get("message", r))
    except Exception as e: print("Instagram token refresh skipped:", e)
    _ig_token = tok; return tok

def instagram(folder, post):
    import requests
    global IG
    IG = f"https://{ig_host()}/v21.0"
    uid, tok = os.environ["IG_USER_ID"].strip(), ig_token()
    path = os.path.join(folder, "video.mp4"); size = os.path.getsize(path)
    data = {"media_type": "REELS", "upload_type": "resumable", "caption": post["instagram"]["caption"][:2200],
            "share_to_feed": "true", "access_token": tok}
    if os.path.exists(os.path.join(folder, "cover.jpg")):
        data["cover_url"] = f"https://raw.githubusercontent.com/{os.environ['REPO']}/{os.environ.get('BRANCH', 'main')}/{folder}/cover.jpg"
    r = requests.post(f"{IG}/{uid}/media", data=data, timeout=60).json()
    if "id" not in r: raise RuntimeError(r)
    cid = r["id"]
    # Send the video file straight to Instagram (no public video link needed)
    with open(path, "rb") as f:
        u = requests.post(r.get("uri") or f"https://rupload.facebook.com/ig-api-upload/v21.0/{cid}", data=f, timeout=600,
                          headers={"Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(size)})
    if u.status_code >= 300: raise RuntimeError(f"video upload {u.status_code}: {u.text[:300]}")
    for _ in range(60):
        s = requests.get(f"{IG}/{cid}", params={"fields": "status_code,status", "access_token": tok}, timeout=30).json()
        if s.get("status_code") == "FINISHED": break
        if s.get("status_code") == "ERROR": raise RuntimeError(s)
        time.sleep(10)
    else: raise RuntimeError("Instagram took too long to process the video")
    p = requests.post(f"{IG}/{uid}/media_publish", data={"creation_id": cid, "access_token": tok}, timeout=60).json()
    if "id" not in p: raise RuntimeError(p)
    out = {"id": p["id"]}
    try:
        out["url"] = requests.get(f"{IG}/{p['id']}", params={"fields": "permalink", "access_token": tok}, timeout=30).json().get("permalink")
    except Exception: pass
    print("Instagram published:", out.get("url") or p["id"]); return out

# ---------------- TikTok ----------------
TT = "https://open.tiktokapis.com/v2"
_tt_token = None

def tt_token():
    """TikTok access tokens last 24 hours, so a fresh one is made from the refresh token every run."""
    global _tt_token
    if _tt_token: return _tt_token
    import requests
    r = requests.post(f"{TT}/oauth/token/", timeout=30, headers={"Content-Type": "application/x-www-form-urlencoded"}, data={
        "client_key": os.environ["TIKTOK_CLIENT_KEY"], "client_secret": os.environ["TIKTOK_CLIENT_SECRET"],
        "grant_type": "refresh_token", "refresh_token": os.environ["TIKTOK_REFRESH_TOKEN"]}).json()
    if not r.get("access_token"): raise RuntimeError(f"TikTok login expired, run 'Connect TikTok' again: {r}")
    mask(r["access_token"]); mask(r.get("refresh_token"))
    if r.get("refresh_token") and r["refresh_token"] != os.environ["TIKTOK_REFRESH_TOKEN"]:
        if not save_secret("TIKTOK_REFRESH_TOKEN", r["refresh_token"]):
            print("WARNING: TikTok gave a new refresh token but it couldn't be saved. Add the GH_PAT secret.")
    _tt_token = r["access_token"]; return _tt_token

def tiktok(folder, post):
    import requests
    tok = tt_token(); path = os.path.join(folder, "video.mp4"); size = os.path.getsize(path)
    H = {"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8"}
    src = {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": size, "total_chunk_count": 1}
    mode = os.environ.get("TIKTOK_MODE", "auto").lower()  # auto | direct | inbox
    init, level = None, None
    if mode in ("auto", "direct"):
        ci = requests.post(f"{TT}/post/publish/creator_info/query/", headers=H, timeout=30).json()
        levels = (ci.get("data") or {}).get("privacy_level_options") or ["SELF_ONLY"]
        level = "PUBLIC_TO_EVERYONE" if "PUBLIC_TO_EVERYONE" in levels else levels[0]
        init = requests.post(f"{TT}/post/publish/video/init/", headers=H, timeout=60, json={
            "post_info": {"title": post["tiktok"]["caption"][:2200], "privacy_level": level, "disable_comment": False},
            "source_info": src}).json()
        code = (init.get("error") or {}).get("code", "ok")
        if code != "ok":
            # Until TikTok approves the app, it can't post publicly: send it to the TikTok inbox instead
            if mode == "auto" and ("unaudited" in code or "scope" in code or "spam" in code):
                print("TikTok direct post not allowed yet (", code, ") -> sending to TikTok inbox"); init = None
            else: raise RuntimeError(init)
    if init is None:
        init = requests.post(f"{TT}/post/publish/inbox/video/init/", headers=H, json={"source_info": src}, timeout=60).json()
        if (init.get("error") or {}).get("code", "ok") != "ok": raise RuntimeError(init)
        level = "INBOX (open TikTok and tap the notification to post)"
    with open(path, "rb") as f:
        requests.put(init["data"]["upload_url"], data=f, timeout=600,
                     headers={"Content-Type": "video/mp4", "Content-Range": f"bytes 0-{size-1}/{size}"}).raise_for_status()
    print("TikTok uploaded:", level); return {"publish_id": init["data"]["publish_id"], "privacy": level}

PLATFORMS = [("youtube", youtube, "YT_REFRESH_TOKEN"), ("instagram", instagram, "IG_ACCESS_TOKEN"),
             ("tiktok", tiktok, "TIKTOK_REFRESH_TOKEN")]

failed = False
for pj in sorted(glob.glob("queue/*/post.json")):
    folder = os.path.dirname(pj); post = load(pj); st = load(os.path.join(folder, "status.json"), {})
    if not post: print("skipping, post.json unreadable:", pj); continue
    for name, fn, key in PLATFORMS:
        if not os.environ.get(key) or name not in post or st.get(name, {}).get("ok"): continue
        print(f"--- {folder}: {name}")
        try: st[name] = {"ok": True, **fn(folder, post)}
        except Exception as e:
            failed = True; st[name] = {"ok": False, "error": str(e)[:500]}; print(f"{name} FAILED:", e)
        json.dump(st, open(os.path.join(folder, "status.json"), "w"), indent=1)
sys.exit(1 if failed else 0)
