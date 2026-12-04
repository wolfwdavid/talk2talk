"""Turns data/raw.jsonl into the import file for the IndieRadar app.

  python tools/build_seed.py batches   # write untagged candidate reviews to data/tag/in/*.json
  python tools/build_seed.py seed      # merge data/tag/out/*.json, compute leads, write data/seed.json

Tagging itself (asks_language / complains_translation / en_translation) is done by an
LLM on the batch files; this script never scores with AI (spec section 4).
"""
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from collect import DATA, LANGS

TAG_IN, TAG_OUT = DATA / "tag" / "in", DATA / "tag" / "out"
BATCH = 100

# Recall-first candidate filter, NOT a tagger: a review that mentions none of these cannot be
# asking for the language or complaining about its translation, so it is tagged false without
# an LLM call. Everything that matches goes to the LLM (spec 9: unchecked keyword lists never decide).
HINTS = {
    "schinese": ["中文", "汉化", "漢化", "简中", "简体", "翻译", "机翻", "本地化", "语言", "汉语"],
    "tchinese": ["中文", "繁中", "繁體", "繁体", "漢化", "翻譯", "機翻", "在地化", "語言"],
    "russian": ["русск", "перевод", "локализ", "язык", "русифик", "субтитр"],
    "brazilian": ["portugu", "pt-br", "ptbr", "pt br", "tradu", "legenda", "localiza", "idioma", "dublag"],
    "latam": ["español", "espanol", "castellano", "tradu", "idioma", "subtítul", "subtitul", "localiza", "latino"],
    "spanish": ["español", "espanol", "castellano", "tradu", "idioma", "subtítul", "subtitul", "localiza"],
    "german": ["deutsch", "übersetz", "ubersetz", "sprache", "lokalis", "untertitel"],
    "french": ["français", "francais", "traduction", "traduit", "langue", " vf", "sous-titr", "localis"],
    "japanese": ["日本語", "翻訳", "ローカライズ", "言語", "和訳"],
    "koreana": ["한국어", "한글", "번역", "한패", "현지화", "언어"],
    "polish": ["polsk", "tłumacz", "tlumacz", "język", "jezyk", "spolszcz", "napisy", "lokaliz"],
    "turkish": ["türkçe", "turkce", "çeviri", "ceviri", "dil dest", "yama", "yerelleştir"],
}


def is_candidate(lang, text):
    t = text.lower()
    return any(h in t for h in HINTS[lang])


def support(game, lang):
    codes = game["supported_codes"]
    if lang in codes:
        return "yes"
    return "sibling" if LANGS[lang][2] in codes else "no"


def load_games():
    lines = (DATA / "raw.jsonl").read_text(encoding="utf-8").splitlines()
    games = {}
    for l in lines:
        try:
            g = json.loads(l)
            games[g["appid"]] = g  # last copy wins
        except json.JSONDecodeError:  # the collector may be mid-write on the last line
            pass
    return list(games.values())


def load_tags():
    tags = {}
    for f in TAG_OUT.glob("*.json"):
        try:
            for t in json.loads(f.read_text(encoding="utf-8")):
                tags[str(t["review_id"])] = t
        except (json.JSONDecodeError, KeyError, TypeError) as e:
            print(f"bad tag file {f.name}: {e}")
    return tags


def batches():
    TAG_IN.mkdir(parents=True, exist_ok=True)
    TAG_OUT.mkdir(parents=True, exist_ok=True)
    seen = set(load_tags())
    for f in TAG_IN.glob("*.json"):  # already handed out, even if not tagged yet
        seen |= {i["review_id"] for i in json.loads(f.read_text(encoding="utf-8"))["items"]}
    todo = {}
    for g in load_games():
        for r in g["reviews"]:
            if r["review_id"] not in seen and is_candidate(r["lang_code"], r["text"]):
                todo.setdefault(r["lang_code"], []).append({
                    "review_id": r["review_id"], "game_supports_language": support(g, r["lang_code"]) == "yes",
                    "text": r["text"][:800]})
    n = len(list(TAG_IN.glob("*.json")))
    for lang, items in todo.items():
        for i in range(0, len(items), BATCH):
            n += 1
            (TAG_IN / f"b{n:03d}_{lang}.json").write_text(json.dumps(
                {"language": LANGS[lang][1], "items": items[i:i + BATCH]}, ensure_ascii=False, indent=1), encoding="utf-8")
    print({k: len(v) for k, v in todo.items()}, "total", sum(map(len, todo.values())))


def lead_for(g, lang, tags, now):
    n, pos = g["stats"][lang]
    total = g["stats"]["all"][0]
    if not n or not total:
        return None
    sample = [r for r in g["reviews"] if r["lang_code"] == lang]
    asks = sum(1 for r in sample if tags.get(r["review_id"], {}).get("asks_language"))
    complaints = sum(1 for r in sample if tags.get(r["review_id"], {}).get("complains_translation"))
    sup = support(g, lang)
    types = []
    if n >= 10 and sup == "no":
        types.append("missing_language")
    if asks >= 3:
        types.append("language_requests")
    if sup == "yes" and complaints >= 3:
        types.append("weak_translation")
    if n >= 10 and sup == "sibling":
        types.append("partial_match")
    if not types:
        return None
    newest = g.get("latest_review_at")
    active = None if newest is None else now - newest < 90 * 86400
    price = g["price_usd"]
    hits = (price is not None and price > 5) + (total > 200) + bool(active)
    name = LANGS[lang][1]
    sup_txt = {"no": f"no {name} support", "yes": f"{name} is supported",
               "sibling": f"only {LANGS[LANGS[lang][2]][1] if LANGS[lang][2] in LANGS else 'Portuguese (Portugal)'} is supported"}[sup]
    reason = f"{n:,} {name} reviews ({n / total:.1%} of all reviews)"
    if sample:
        reason += f"; of the {len(sample)} most helpful from the last year, {asks} ask for {name}"
        if complaints:
            reason += f" and {complaints} complain about the translation"
    return {
        "appid": g["appid"], "lang_code": lang, "lead_types": ",".join(types),
        "lang_reviews": n, "lang_share": round(n / total, 4), "lang_positive_adj": round(((pos or 0) + 5) / (n + 10), 4),
        "ask_count": asks, "complaint_count": complaints, "supported": sup, "active": active,
        "has_contact": bool(g["website"] or g["support_email"]),
        "budget_hint": ["unlikely", "unlikely", "unclear", "likely"][hits],
        "reason": reason + f"; {sup_txt}.",
    }


DRAFT_IN, DRAFT_OUT = DATA / "draft" / "in", DATA / "draft" / "out"


def draft_jobs(top=60, per_file=30):
    """Facts for the strongest leads, for an LLM to turn into outreach emails (spec 10.2)."""
    DRAFT_IN.mkdir(parents=True, exist_ok=True)
    DRAFT_OUT.mkdir(parents=True, exist_ok=True)
    s = json.loads((DATA / "seed.json").read_text(encoding="utf-8"))
    names = {g["appid"]: g for g in s["games"]}
    quotes = {}
    for r in s["reviews"]:
        if r["asks_language"] and r["en_translation"]:
            quotes.setdefault((r["appid"], r["lang_code"]), r["en_translation"])
    leads = sorted(s["leads"], key=lambda l: (-l["ask_count"], -l["lang_reviews"]))
    picked = leads[:top]
    for lang in LANGS:  # every language gets drafts for its own top 5
        picked += [l for l in leads if l["lang_code"] == lang][:5]
    done = {(d["appid"], d["lang_code"]) for f in DRAFT_OUT.glob("*.json") for d in json.loads(f.read_text(encoding="utf-8"))}
    jobs = list({(l["appid"], l["lang_code"]): {
        "appid": l["appid"], "lang_code": l["lang_code"], "game": names[l["appid"]]["name"],
        "developer": names[l["appid"]]["developer"], "language": LANGS[l["lang_code"]][1],
        "reviews_in_language": l["lang_reviews"], "share_percent": round(l["lang_share"] * 100, 1),
        "sampled_reviews_asking_for_language": l["ask_count"],
        "sampled_reviews_complaining_about_translation": l["complaint_count"], "supported": l["supported"],
        "player_quote_translated": quotes.get((l["appid"], l["lang_code"])),
    } for l in picked if (l["appid"], l["lang_code"]) not in done}.values())
    n = len(list(DRAFT_IN.glob("*.json")))
    for i in range(0, len(jobs), per_file):
        n += 1
        (DRAFT_IN / f"d{n:03d}.json").write_text(json.dumps(jobs[i:i + per_file], ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(jobs), "draft jobs")


def seed():
    tags, now = load_tags(), time.time()
    drafts = {(d["appid"], d["lang_code"]): d["ai_draft"]
              for f in DRAFT_OUT.glob("*.json") for d in json.loads(f.read_text(encoding="utf-8"))}
    out = {"languages": [{"code": c, "store_label": v[0], "display_name": v[1], "sibling_code": v[2], "priority": 1}
                         for c, v in LANGS.items()],
           "games": [], "review_stats": [], "reviews": [], "leads": []}
    for g in load_games():
        out["games"].append({**{k: g[k] for k in ("appid", "name", "price_usd", "coming_soon", "release_date", "developer",
                                                   "publisher", "website", "support_email", "capsule_url")},
                             "genres": ", ".join(g["genres"]), "supported_codes": ",".join(g["supported_codes"]),
                             "total_reviews": g["stats"]["all"][0], "total_positive": g["stats"]["all"][1]})
        out["review_stats"] += [{"appid": g["appid"], "lang_code": l, "reviews": s[0], "positive": s[1]}
                                for l, s in g["stats"].items() if s[0] is not None]
        lead_langs = set()
        for lang in LANGS:
            lead = lead_for(g, lang, tags, now)
            if lead:
                d = drafts.get((g["appid"], lang), "")
                n = lead["ask_count"]
                words = "zero one two three four five six seven eight nine ten eleven twelve".split()
                # a draft written before later tagging changed the counts is stale: drop it, the app falls back to the template
                fresh = f"{lead['lang_reviews']:,}" in d and (not n or str(n) in d or (n < 13 and words[n] in d.lower()))
                lead["ai_draft"] = d if fresh else None
                out["leads"].append(lead)
                lead_langs.add(lang)
        for r in g["reviews"]:  # ship only evidence quotes for leads, not full review copies (spec 7)
            t = tags.get(r["review_id"])
            if t and r["lang_code"] in lead_langs and (t.get("asks_language") or t.get("complains_translation")):
                short = r["text"] if len(r["text"]) <= 300 else r["text"][:300] + "…"  # short quotes only
                out["reviews"].append({**r, "text": short, "appid": g["appid"],
                                       "created_at": datetime.fromtimestamp(r["created_at"], timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"),
                                       "asks_language": bool(t.get("asks_language")),
                                       "complains_translation": bool(t.get("complains_translation")),
                                       "en_translation": t.get("en_translation")})
    (DATA / "seed.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print({k: len(v) for k, v in out.items()}, f"{(DATA / 'seed.json').stat().st_size / 1e6:.1f} MB")


def selfcheck():
    g = {"appid": 1, "latest_review_at": 1500, "supported_codes": ["english", "spanish"], "price_usd": 9.99, "website": None, "support_email": None,
         "stats": {"all": [1000, 900], "brazilian": [140, 130], "latam": [20, 18], "german": [5, 5]},
         "reviews": [{"review_id": str(i), "lang_code": "brazilian", "text": "", "created_at": 1000} for i in range(4)]}
    tags = {str(i): {"asks_language": True} for i in range(3)}
    b = lead_for(g, "brazilian", tags, 2000)
    assert b["lead_types"] == "missing_language,language_requests" and b["ask_count"] == 3 and b["lang_share"] == 0.14
    assert b["lang_positive_adj"] == 0.9 and b["budget_hint"] == "likely", b
    assert lead_for(g, "latam", tags, 2000)["lead_types"] == "partial_match"
    assert lead_for(g, "german", tags, 2000) is None
    assert is_candidate("brazilian", "Falta tradução PT-BR") and not is_candidate("brazilian", "jogo bom")


if __name__ == "__main__":
    selfcheck()
    {"batches": batches, "seed": seed, "drafts": draft_jobs}[sys.argv[1]]()
