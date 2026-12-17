"""Turns the tags in post.json into descriptive YouTube tags, different for every video:
- title: the video's own title + up to 3 hashtags about that story + #shorts (YouTube allows 100 characters)
- description: 8-12 hashtags straight after the caption, above the sources
- hidden search tags: story tags first, then general ones (YouTube allows 500 characters)"""
import re

GENERAL = ["history", "weird history", "true story", "history facts", "animated history", "history shorts", "funny history"]
DULL = {re.sub(r"\W", "", g) for g in GENERAL} | {"shorts", "short", "animation", "cartoon", "facts", "video", "viral", "fyp", "reels"}

def key(t): return re.sub(r"\W", "", t.lower())

def hashtag(t):   # "great michigan pizza funeral" -> "#GreatMichiganPizzaFuneral"
    words = re.findall(r"\w+", t.replace("'", "").replace("\u2019", ""))
    return "#" + "".join(w if any(c.isupper() for c in w) else w.upper() if re.fullmatch(r"ww[12i]+|[ivx]{2,}|usa?|uk", w) else w[:1].upper() + w[1:] for w in words)

def build(p):
    title, desc = p["title"], p["description"]
    used = re.findall(r"#(\w+)", title + " " + desc)
    story, seen = [], set()
    for t in list(p.get("tags", [])) + used:
        t = t.strip().lstrip("#"); k = key(t)
        if not k or k in DULL or k in seen: continue
        seen.add(k); story.append(t)
    words = [t for t in story if not key(t).isdigit() and len(key(t)) <= 26]   # a bare year does not work as a hashtag
    # title
    title = re.sub(r"(\s*#\w+)+\s*$", "", title).strip(); picked = []
    for t in words:
        h = hashtag(t); others = [key(x) for x in picked]
        if len(picked) == 3: break
        if any(key(h) in o or o in key(h) for o in others): continue
        if len(" ".join([title, *picked, h, "#shorts"])) <= 100: picked.append(h)
    title = " ".join([title, *picked, "#shorts"]) if len(title) <= 92 else title[:100]
    # description
    general = ["#History", "#WeirdHistory", "#TrueStory", "#shorts"]
    if "legend" in desc.lower(): general.remove("#TrueStory")
    line = " ".join(dict.fromkeys(picked + [hashtag(t) for t in words[:8]] + general))
    desc = re.sub(r"\n+(#\w+[ \t]*)+\s*$", "", desc.strip())
    head, sep, rest = desc.partition("\n\nSources:")
    desc = (head.strip() + "\n\n" + line + sep + rest)[:4900]
    # hidden tags
    tags, size = [], 0
    for t in story + [g for g in GENERAL if not (g == "true story" and "legend" in desc.lower())]:
        n = len(t) + (2 if " " in t else 0) + 1
        if size + n > 480: break
        tags.append(t); size += n
    return title, desc, tags
