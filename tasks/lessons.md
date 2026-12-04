# Lessons — Bluehost AI Builder / talk2talk

## Bluehost AI Builder
- Keep each builder request under ~3,000 characters. A ~4,200-character request arrived cut off with no error; the builder only acted on its last part. Split big changes into numbered parts and confirm each landed.
- After sending a request, read the builder's reply text: it says what it did NOT do (e.g. "only partly applied"). Don't assume.
- A published site shares its database with the preview. The builder refuses to delete records there; avoid creating test data on a published site.
- Builder changes reach the live site only after "Publish" > "Publish changes".
- The builder has no built-in LLM. Plan AI features as pre-generated data (imported) or as an API-key mode.
- The Share button only gives a preview link; there is no collaborator invite. Share the workflow as a document instead.

## Data and imports
- Check that an API still works before building on it (Steam `/appreviews` had been shut off).
- Sample what you collect before collecting a lot: the 50 newest reviews almost never mentioned language; the most helpful reviews of the last year did.
- Upload limit on the import page is below 2.5 MB; keep files under 600 KB and upload parents before children.
- Never use a "clear all" action on live data that real users write to.
- Freeze a copy of a file that a background job is still appending to before building from it.

## Agents
- Put tagging rules in one instruction file and point every agent at it; validate every output against its input (ids, order, JSON) before using it.
- Pre-generated text that cites numbers must be re-checked against the final data; drop it automatically when the numbers change.

## Process
- Ask once about genuine forks (build target, how to combine apps, what to share); otherwise proceed.
- Report what was not verified, every time.
