"""Uploads every video folder in queue/ to the platforms that are set up.
Each folder holds: video.mp4, cover.jpg, captions.srt (optional) and post.json.
Results are saved in status.json in the same folder, so nothing is uploaded twice."""
import glob, json, os, sys, time

def load(p, d=None):
    try: return json.load(open(p, encoding="utf-8"))
    except Exception: return d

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
    body = {"snippet": {"title": p["title"][:100], "description": p["description"][:4900], "tags": p.get("tags", []),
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
def instagram(folder, post):
    import requests
    uid, tok = os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"]
    raw = f"https://raw.githubusercontent.com/{os.environ['REPO']}/{os.environ.get('BRANCH', 'main')}/{folder}"
    G = "https://graph.instagram.com/v21.0"
    r = requests.post(f"{G}/{uid}/media", data={"media_type": "REELS", "video_url": f"{raw}/video.mp4", "cover_url": f"{raw}/cover.jpg",
                                                "caption": post["instagram"]["caption"], "share_to_feed": "true", "access_token": tok}).json()
    if "id" not in r: raise RuntimeError(r)
    cid = r["id"]
    for _ in range(60):
        s = requests.get(f"{G}/{cid}", params={"fields": "status_code,status", "access_token": tok}).json()
        if s.get("status_code") == "FINISHED": break
        if s.get("status_code") == "ERROR": raise RuntimeError(s)
        time.sleep(10)
    p = requests.post(f"{G}/{uid}/media_publish", data={"creation_id": cid, "access_token": tok}).json()
    if "id" not in p: raise RuntimeError(p)
    print("Instagram published:", p["id"]); return {"id": p["id"]}

# ---------------- TikTok ----------------
def tiktok(folder, post):
    import requests
    tok = os.environ["TIKTOK_ACCESS_TOKEN"]; path = os.path.join(folder, "video.mp4"); size = os.path.getsize(path)
    H = {"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8"}
    ci = requests.post("https://open.tiktokapis.com/v2/post/publish/creator_info/query/", headers=H).json()
    levels = ci.get("data", {}).get("privacy_level_options", ["SELF_ONLY"])
    level = "PUBLIC_TO_EVERYONE" if "PUBLIC_TO_EVERYONE" in levels else levels[0]
    init = requests.post("https://open.tiktokapis.com/v2/post/publish/video/init/", headers=H, json={
        "post_info": {"title": post["tiktok"]["caption"][:2200], "privacy_level": level, "disable_comment": False},
        "source_info": {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": size, "total_chunk_count": 1}}).json()
    if init.get("error", {}).get("code") not in (None, "ok"): raise RuntimeError(init)
    up = init["data"]["upload_url"]
    requests.put(up, data=open(path, "rb"), headers={"Content-Type": "video/mp4", "Content-Range": f"bytes 0-{size-1}/{size}"}).raise_for_status()
    print("TikTok uploaded, privacy:", level); return {"publish_id": init["data"]["publish_id"], "privacy": level}

PLATFORMS = [("youtube", youtube, "YT_REFRESH_TOKEN"), ("instagram", instagram, "IG_ACCESS_TOKEN"), ("tiktok", tiktok, "TIKTOK_ACCESS_TOKEN")]

failed = False
for pj in sorted(glob.glob("queue/*/post.json")):
    folder = os.path.dirname(pj); post = load(pj); st = load(os.path.join(folder, "status.json"), {})
    for name, fn, key in PLATFORMS:
        if not os.environ.get(key) or name not in post or st.get(name, {}).get("ok"): continue
        print(f"--- {folder}: {name}")
        try: st[name] = {"ok": True, **fn(folder, post)}
        except Exception as e:
            failed = True; st[name] = {"ok": False, "error": str(e)[:500]}; print(f"{name} FAILED:", e)
        json.dump(st, open(os.path.join(folder, "status.json"), "w"), indent=1)
sys.exit(1 if failed else 0)
