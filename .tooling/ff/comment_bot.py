#!/usr/bin/env python3
"""FundFinder first-comment bot (free). Adds the organiser's application link as a
comment under every Page post/reel that says 'in the comments'. Safe to re-run:
it skips posts the Page has already commented on.
Env: FB_PAGE_TOKEN (Page access token), FB_PAGE_ID. Use --dry-run to print only."""
import os, re, sys, json, difflib, urllib.request, urllib.parse

PAGE = os.environ.get("FB_PAGE_ID", "106941541688478")
TOKEN = os.environ.get("FB_PAGE_TOKEN", "")
DRY = "--dry-run" in sys.argv
G = "https://graph.facebook.com/v21.0"
SITE = "https://fundfinder.ng"
# Exact links for hand-made reels (phrase in the post -> official application page)
OVERRIDES = {
  "ICSI Fellowship": "https://icsi.lbs.edu.ng/",
  "Jacobs CIFAR": "https://jacobsfoundation.org/activity/jacobs-foundation-research-fellowship-program/",
  "LAWA Fellowship": "https://www.law.georgetown.edu/wlppfp/lawa-fellowship-program/application-for-the-lawa-fellowship-program/",
  "Liveability Challenge": "https://www.theliveabilitychallenge.org/participate",
}
MARK = re.compile(r"in the comments|link in (the )?comment", re.I)

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "ff-comment-bot"})
    return urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore")

def graph(path, **p):
    p["access_token"] = TOKEN
    return json.loads(get(f"{G}/{path}?{urllib.parse.urlencode(p)}"))

def post(path, **p):
    p["access_token"] = TOKEN
    data = urllib.parse.urlencode(p).encode()
    return json.loads(urllib.request.urlopen(f"{G}/{path}", data, timeout=30).read())

def norm(s):
    return re.sub(r"[^a-z0-9 ]", " ", s.lower())

def ticker():
    t = json.loads(get(f"{SITE}/data/ticker.json"))
    return [x for v in t.values() if isinstance(v, list) for x in v if isinstance(x, dict) and x.get("href")]

def apply_link(href):
    h = get(f"{SITE}/{href}")
    for m in re.finditer(r'<a[^>]+href="(https?://[^"]+)"[^>]*>(.*?)</a>', h, re.S):
        u, t = m.group(1), re.sub("<[^>]+>", "", m.group(2))
        if "apply" in t.lower() and "fundfinder" not in u:
            return u
    return None

def match(text, items):
    head = norm(text)
    best, score = None, 0
    for it in items:
        s = difflib.SequenceMatcher(None, head[:160], norm(it["title"])[:160]).ratio()
        # also reward title words found in the post
        words = [w for w in norm(it["title"]).split() if len(w) > 4][:8]
        s += sum(w in head for w in words) / max(len(words), 1)
        if s > score: best, score = it, s
    return best, score

def why(e):
    # Print Facebook's own error reason (never the token)
    try:
        b = json.loads(e.read().decode("utf-8", "ignore")).get("error", {})
        return f"{e} | type={b.get('type')} code={b.get('code')} sub={b.get('error_subcode')} msg={b.get('message')}"
    except Exception:
        return str(e)

def main():
    print("token set:", bool(TOKEN), "length:", len(TOKEN))
    items = ticker()
    posts = []
    for edge, fl in (("published_posts", "id,message,created_time"), ("video_reels", "id,description,created_time")):
        try:
            r = graph(f"{PAGE}/{edge}", fields=fl, limit=25)
            posts += r.get("data", [])
            print("edge", edge, "posts:", len(r.get("data", [])))
        except Exception as e:
            print("skip edge", edge, why(e))
    for p in posts:
        text = p.get("message") or p.get("description") or ""
        if not MARK.search(text):
            continue
        try:
            cs = graph(f"{p['id']}/comments", fields="from", limit=50).get("data", [])
        except Exception as e:
            print("skip comments read", p["id"], why(e)); continue
        if any(c.get("from", {}).get("id") == PAGE for c in cs):
            continue
        link = None
        for key, url in OVERRIDES.items():
            if key.lower() in text.lower():
                link = url; it = {"href": key}; break
        if not link:
            it, sc = match(text, items)
            if not it or sc < 1.3:
                print("no confident match, skipped:", p["id"], text[:60]); continue
            link = apply_link(it["href"])
        if not link:
            print("no apply link on page:", it["href"]); continue
        msg = f"Apply here (official page): {link}"
        print(("DRY " if DRY else "") + "comment on", p["id"], "->", msg)
        if not DRY:
            try:
                post(f"{p['id']}/comments", message=msg)
            except Exception as e:
                print("comment failed", p["id"], why(e))

if __name__ == "__main__":
    main()
