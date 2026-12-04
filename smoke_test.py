"""Smoke test for the Talent Radar site and its /api/v1 endpoints.

Usage: python smoke_test.py [base_url]
"""
import json
import sys
import urllib.error
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else
        "https://8000-sbx-fe012039287d456da144.fef3b.app.bluehost.ai").rstrip("/")
API = BASE + "/api/v1"
failures = []


def fetch(url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={
        # Accept JSON: without it the API redirects unauthenticated calls to /login
        "Content-Type": "application/json", "Accept": "application/json",
        "User-Agent": "smoke-test"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:  # network errors count as a failed check, not a crash
        return 0, str(e)


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        failures.append(name)


def api(path, body=None, expect=200):
    status, text = fetch(API + path, body)
    try:
        payload = json.loads(text)
    except ValueError:
        payload = None
    ok = status == expect and (expect != 200 or (isinstance(payload, dict) and "data" in payload))
    check(f"{'POST' if body is not None else 'GET'} /api/v1{path} -> {expect}", ok,
          f"status {status}, {text[:120]!r}")
    return payload["data"] if ok and expect == 200 else None


def first_slug(items):
    if isinstance(items, dict):  # paginated or keyed lists
        items = next((v for v in items.values() if isinstance(v, list)), [])
    return items[0].get("slug") if items and isinstance(items[0], dict) else None


# Pages
for page in ["/", "/radar", "/markets", "/readout", "/leaderboard", "/developers",
             "/login", "/register", "/about", "/contact"]:
    status, text = fetch(BASE + page)
    check(f"page {page} -> 200", status == 200 and "<html" in text.lower(), f"status {status}")
    if status == 403 and "Just a moment" in text:
        sys.exit("Blocked by the host's bot check (preview sandbox). Run against the published URL.")

# Read endpoints
api("/overview")
api("/changes")
api("/signals?per_page=5")
api("/leaderboard")
api("/skills?direction=rising")
for name in ["companies", "skills", "cities", "markets"]:
    slug = first_slug(api(f"/{name}"))
    check(f"/{name} returns at least one item with a slug", bool(slug))
    if slug:
        api(f"/{name}/{slug}")

# Readout
readout = api("/readout", {"city": "austin", "industry": "Software", "team_size": 12})
check("readout is not empty", bool(readout))

# Error handling and auth
api("/markets/no-such-market", expect=404)
status, _ = fetch(API + "/me")
check("GET /api/v1/me requires sign-in (401/403)", status in (401, 403), f"status {status}")
status, _ = fetch(API + "/markets/austin-sf-ai-jobs-q1/predictions", {"side": "yes", "amount": 10})
check("POST prediction requires sign-in (401/403)", status in (401, 403), f"status {status}")

print(f"\n{len(failures)} failed" if failures else "\nAll checks passed")
sys.exit(1 if failures else 0)
