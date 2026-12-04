"""IndieRadar collector: builds the cached hackathon dataset from public Steam endpoints.

Usage: python tools/collect.py [max_games]
Resumable: candidates are cached in data/candidates.json, finished games are
appended to data/raw.jsonl (one JSON object per game) and skipped on re-run.
No reviewer profile data is kept.
"""
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
SLEEP = 1.5  # spec: >= 1.5s between Steam requests

# code -> (store label, display name, sibling code)
LANGS = {
    "schinese": ("Simplified Chinese", "Simplified Chinese", "tchinese"),
    "tchinese": ("Traditional Chinese", "Traditional Chinese", "schinese"),
    "russian": ("Russian", "Russian", None),
    "brazilian": ("Portuguese - Brazil", "Brazilian Portuguese", "portuguese"),
    "latam": ("Spanish - Latin America", "Spanish (Latin America)", "spanish"),
    "spanish": ("Spanish - Spain", "Spanish (Spain)", "latam"),
    "german": ("German", "German", None),
    "french": ("French", "French", None),
    "japanese": ("Japanese", "Japanese", None),
    "koreana": ("Korean", "Korean", None),
    "polish": ("Polish", "Polish", None),
    "turkish": ("Turkish", "Turkish", None),
}
# every store label we know -> API code (non-priority ones kept for sibling checks)
LABELS = {v[0].lower(): k for k, v in LANGS.items()} | {
    "english": "english", "portuguese - portugal": "portuguese", "portuguese": "portuguese",
    "spanish": "spanish", "italian": "italian", "ukrainian": "ukrainian", "thai": "thai",
    "vietnamese": "vietnamese", "indonesian": "indonesian", "czech": "czech", "dutch": "dutch",
    "swedish": "swedish", "arabic": "arabic", "danish": "danish", "finnish": "finnish",
    "norwegian": "norwegian", "hungarian": "hungarian", "romanian": "romanian",
    "greek": "greek", "bulgarian": "bulgarian",
}
# Steam tag ids used only to find candidates; genres shown come from the store page
TAGS = {"roguelike": 1716, "survival": 1662, "simulation": 599, "strategy": 9,
        "horror": 1667, "story rich": 1742, "co-op": 1685}
INDIE = 492


def get(url, params):
    """Polite GET returning parsed JSON; backs off on 429/403."""
    full = url + "?" + urllib.parse.urlencode(params)
    wait = 60
    for _ in range(5):
        time.sleep(SLEEP)
        try:
            req = urllib.request.Request(full, headers={"User-Agent": "IndieRadar-collector/0.1"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code not in (429, 403, 500, 502, 503):
                raise
            print(f"  HTTP {e.code}, backing off {wait}s", flush=True)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            print(f"  {type(e).__name__}, backing off {wait}s", flush=True)
        time.sleep(wait)
        wait *= 2
    raise RuntimeError("gave up: " + full)


def parse_supported(raw):
    """Steam's HTML language string -> (api codes, unmatched labels)."""
    text = re.split(r"<br", raw or "", maxsplit=1)[0]  # drop the audio-support footnote
    text = html.unescape(re.sub(r"<[^>]+>", "", text)).replace("*", "")
    codes, unmatched = [], []
    for label in (p.strip() for p in text.split(",")):
        if not label:
            continue
        code = LABELS.get(label.lower())
        (codes if code else unmatched).append(code or label)
    return sorted(set(codes)), unmatched


def candidates():
    cache = DATA / "candidates.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    found = {}
    row = re.compile(r'data-ds-appid="(\d+)".*?<span class="title">(.*?)</span>(.*?)</a>', re.S)
    for tag in TAGS.values():
        for start in range(0, 500, 50):
            d = get("https://store.steampowered.com/search/results/", {
                "tags": f"{INDIE},{tag}", "category1": 998, "sort_by": "Reviews_DESC",
                "infinite": 1, "start": start, "count": 50, "cc": "us", "l": "english"})
            for appid, name, rest in row.findall(d.get("results_html", "")):
                m = re.search(r"of the ([\d,]+) user reviews", rest)
                n = int(m.group(1).replace(",", "")) if m else 0
                if 300 <= n <= 40000:  # big enough for a reliable split, small enough to have gaps
                    found[appid] = {"appid": int(appid), "name": html.unescape(name), "reviews": n}
        print(f"tag {tag}: {len(found)} candidates so far", flush=True)
    out = sorted(found.values(), key=lambda g: -g["reviews"])
    cache.write_text(json.dumps(out), encoding="utf-8")
    return out


def reviews(appid, lang, n, **extra):
    """filter 1 = most recent. query_summary is all-time for the language either way."""
    r = get("https://api.steampowered.com/IUserReviewsService/GetAppReviews/v1/", {
        "appid": appid, "languages[0]": lang, "purchase_type": 1, "filter": 1, "num_per_page": n, **extra})
    return r.get("response", {})


def collect(appid):
    d = get("https://store.steampowered.com/api/appdetails", {"appids": appid, "cc": "us", "l": "english"})
    d = d.get(str(appid), {})
    if not d.get("success") or d["data"].get("type") != "game":
        return None
    a = d["data"]
    codes, unmatched = parse_supported(a.get("supported_languages"))
    # shortcut: with ~2.5h of polite crawling, spend it on games with real gaps (>= 3 launch
    # languages unsupported); drop this check for the weekly full refresh.
    if sum(l not in codes for l in LANGS) < 3:
        return "skip"
    price = a.get("price_overview")
    game = {
        "appid": appid, "name": a.get("name"),
        "price_usd": 0 if a.get("is_free") else (price["final"] / 100 if price else None),
        "genres": [g["description"] for g in a.get("genres", [])],
        "supported_codes": codes, "unmatched_labels": unmatched,
        "coming_soon": bool(a.get("release_date", {}).get("coming_soon")),
        "release_date": a.get("release_date", {}).get("date"),
        "developer": ", ".join(a.get("developers", [])), "publisher": ", ".join(a.get("publishers", [])),
        "website": a.get("website") or None,
        "support_email": a.get("support_info", {}).get("email") or None,
        "capsule_url": a.get("header_image"),
        "stats": {}, "reviews": [],
    }
    r = reviews(appid, "all", 1)
    s = r.get("query_summary", {})
    game["stats"]["all"] = [s.get("total_reviews"), s.get("total_positive")]
    game["latest_review_at"] = max((v["timestamp_created"] for v in r.get("reviews", [])), default=None)
    for lang in LANGS:
        # Most helpful reviews of the last year, not the 50 newest the spec suggests: same request
        # count, but newest reviews are mostly one-liners and almost never mention language.
        r = reviews(appid, lang, 100, filter=0, day_range=365)
        s = r.get("query_summary", {})
        game["stats"][lang] = [s.get("total_reviews"), s.get("total_positive")]
        if (s.get("total_reviews") or 0) >= 10:
            game["reviews"] += [{
                "review_id": v["recommendationid"], "lang_code": lang, "text": v.get("review", "")[:1500],
                "voted_up": bool(v.get("voted_up")), "created_at": v.get("timestamp_created"),
            } for v in r.get("reviews", [])]
    return game


def main():
    DATA.mkdir(exist_ok=True)
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 500
    out = DATA / "raw.jsonl"
    done = {json.loads(l)["appid"] for l in out.read_text(encoding="utf-8").splitlines()} if out.exists() else set()
    cands = candidates()
    skip_file = DATA / "skipped.txt"  # appids already seen with too few gaps
    skipped = set(map(int, skip_file.read_text().split())) if skip_file.exists() else set()
    print(f"{len(cands)} candidates, {len(done)} already done, {len(skipped)} skipped", flush=True)
    with out.open("a", encoding="utf-8") as f, skip_file.open("a") as sf:
        for c in cands:
            if len(done) >= limit:
                break
            if c["appid"] in done or c["appid"] in skipped:
                continue
            try:
                g = collect(c["appid"])
            except Exception as e:  # one bad game must not stop the run
                print(f"skip {c['appid']} {c['name']}: {e}", flush=True)
                continue
            if g == "skip":
                sf.write(f"{c['appid']}\n")
                sf.flush()
                continue
            if g and (g["stats"]["all"][0] or 0) >= 100:
                f.write(json.dumps(g, ensure_ascii=False) + "\n")
                f.flush()
                done.add(c["appid"])
                if g["unmatched_labels"]:
                    print(f"  unmatched labels: {g['unmatched_labels']}", flush=True)
                print(f"[{len(done)}] {g['name']} all={g['stats']['all'][0]} langs_supported={len(g['supported_codes'])}", flush=True)


if __name__ == "__main__":
    assert parse_supported("English<strong>*</strong>, Portuguese - Brazil, Klingon<br><strong>*</strong>languages with full audio support") == (["brazilian", "english"], ["Klingon"])
    main()
