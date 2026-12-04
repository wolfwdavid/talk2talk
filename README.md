# talk2talk (Bluehost AI Builder Tour Vibeathon, Dec 3 2026)

Live: https://app-9261f.fef3b.app.bluehost.ai/

Project page: https://peihannnn.github.io/talk2talk-vibeathon/

Large raw data (Steam review dumps, tagged batches, import files) is not in the repo; rebuild it with `tools/collect.py` and `tools/build_seed.py`. `tasks/todo.md` is a local-only handoff file.

| Path | What it is |
| --- | --- |
| `tasks/todo.md` | Handoff: links, state, known issues, to-dos, pitch material |
| `tasks/lessons.md` | Lessons learned (builder limits, data, agents) |
| `talk2talk-workflow.md` | How the app was built, step by step (also a public Google Doc) |
| `tools/collect.py` | Steam collector -> `data/raw.jsonl` |
| `tools/build_seed.py` | Tag batches, lead scoring, draft jobs, import file |
| `data/tag/INSTRUCTIONS.md` | Rules the tagging agents follow |
| `data/tag/in`, `data/tag/out` | Review batches and their AI tags (95 batches) |
| `data/draft/in`, `data/draft/out` | Outreach draft jobs and AI drafts |
| `data/phrases.json` | 96 phrasebook entries (verbatim from reviews) |
| `data/seed.json`, `data/seed_parts/` | Last import file and its < 600 KB upload parts |
| `data/raw_frozen.jsonl` | The 267-game snapshot that is live |
| `data/talk2talk_demo_v3.mp4` | Current demo video (v1, v2 kept for reference) |
| `smoke_test.py` | Old Talent Radar test script (not used by talk2talk) |
