# talk2talk: how it was built

Bluehost AI Builder Tour Vibeathon, December 3, 2026.

Live site: https://app-9261f.fef3b.app.bluehost.ai/
Demo video (59 s): https://drive.google.com/file/d/1G2frT9ltZzNhRogZS-mv2c5y4Kmq2otA/view

## What it is

talk2talk reads public Steam reviews in 12 languages and finds games whose players are asking for a language the game does not support. It shows the evidence (counts, player quotes with English translations, links to Steam), drafts an outreach email for a translator to send, and adds:

- play-money prediction markets on whether a game will add a language
- a language coach that teaches real phrases from player reviews
- open language packs (phrase + meaning pairs) that native speakers verify, towards "native-first" AI
- an "Ask talk2talk" help assistant on every page

Starting point: the IndieRadar spec (IndieRadar-spec.md), adapted for the Bluehost AI Builder instead of PHP + cPanel.

## The two halves

| Part | Where it runs | What it does |
| --- | --- | --- |
| App | Bluehost AI Builder (pages, database, import page) | Shows the data; holds no sample data |
| Data pipeline | Local Python scripts + AI agents | Collects Steam data, tags and translates reviews, scores leads, writes the import file |

The app only gets data through its JSON import page. That kept the builder simple and let the data be prepared carefully outside it.

## Step 1: Build the app in the AI Builder

Each step was one plain-English request in the builder chat. In order:

1. **Base app** (from the spec): lead feed with a language filter first, game evidence page, outreach draft page (no send button), market view per language, and a JSON import page that upserts rows. Rule: no sample data, show "unknown" instead of 0.
2. **Fixes after checking real data:** share % divided by the wrong total; language codes shown raw; thousands separators; ignore generic genres.
3. **AI draft column:** leads accept a pre-written `ai_draft`; the draft page shows it labelled "AI draft", with the template as a fallback.
4. **Combine with Talent Radar:** play-money prediction markets on the top leads (opening odds from review evidence), staking with a nickname, leaderboard.
5. **Rename and restyle:** name "talk2talk"; dark "intelligence terminal" look copied from the Talent Radar app (Plus Jakarta Sans, teal #2dd4bf, mono uppercase labels, card grid for markets).
6. **Communication-gap copy + Language Coach:** a chat agent with tools (teach a phrase, quiz, real review, gap stats, top leads, find a game); every answer is a labelled card showing which tools it used.
7. **Language packs:** per-language downloads (JSON / JSONL), native-speaker "Correct" / "Suggest a fix" for play credits.
8. **Help assistant:** "Ask talk2talk" button on every page, same agent engine plus help topics and live site stats.
9. **Landing page + polish:** radar drawn from real numbers, stat tiles, how-it-works, top gaps, quotes; styled 404; accessibility and motion pass.

Tips learned:
- Keep each request under about 3,000 characters; longer ones get cut off silently.
- Check every change on real data before the next request.
- The builder has no built-in AI. The coach and assistant run as rule-based agents until an Anthropic API key is added under Settings > Secrets.
- On a published site the builder cannot delete records.

## Step 2: Collect Steam data (`tools/collect.py`)

- Store details: `store.steampowered.com/api/appdetails`.
- Reviews: Steam retired `/appreviews` on Oct 22, 2026. Use `api.steampowered.com/IUserReviewsService/GetAppReviews/v1/` with `languages[0]=<code>`, `purchase_type=1`. No key needed.
- Per game: totals for all languages, then for each of the 12 languages the all-time count plus the 100 most helpful reviews of the last year (`filter=0`, `day_range=365`). The newest reviews are mostly one-liners that never mention language.
- Candidates come from Steam search (indie + roguelike, survival, simulation, strategy, horror, story-rich, co-op), 300 to 40,000 reviews, skipping games that already support nearly all 12 languages.
- Polite: 1.5 s between requests, back off on errors, resumable.

## Step 3: Tag and translate reviews

- A keyword filter only picks candidate reviews that might mention language; it never decides.
- AI agents read each candidate and set `asks_language`, `complains_translation` and a short English translation, using one written instruction file (`data/tag/INSTRUCTIONS.md`).
- AI never creates a score; scores are plain counts.
- Not done yet: native-speaker check of 30 tagged reviews per language.

## Step 4: Score leads and build the import (`tools/build_seed.py`)

- Lead types: missing language (10+ reviews, not supported), language requests (3+ sampled reviews ask), weak translation, partial match (only a sibling variant supported).
- Signals: reviews in language, share, adjusted positive rate, asks, complaints, active, has contact, budget guess (always labelled a guess).
- AI outreach drafts are written for the strongest leads and dropped automatically if their numbers no longer match the data.
- Import files must stay under about 600 KB each (larger uploads fail); split with parents first.

## Step 5: Publish

- Publish uses the free `*.fef3b.app.bluehost.ai` address (no purchase).
- Lock the import page after importing; unlock it from the app dashboard before the next import. Never use "Clear imported data" on the live site.

## Numbers on the live site

267 games, 1,966 leads, 1,876 translated player quotes, 169 AI outreach drafts, 96 phrases, 63 prediction markets, 12 languages.

## Open items

- Native-speaker verification of the tagging
- Live AI for the coach and assistant (needs an API key)
- Legal check on commercial use of Steam data before charging money
- Phone layout check
