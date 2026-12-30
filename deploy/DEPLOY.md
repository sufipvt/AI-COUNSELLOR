# Put the AI counsellor on mbbspathfinder.com (test mode)

Updated 30 Dec 2026.

## What changed

**AI-COUNSELLOR repo**, branch `live-site-integration` (https://github.com/sufipvt/AI-COUNSELLOR/tree/live-site-integration):

- The colleges node now uses the live website API instead of the mock college:
  `GET /colleges` (to find the college), `GET /colleges/{slug}` (fees, seats, NMC recognition,
  WDOMS, NMC 2021 rules, NMC alerts) and `GET /colleges/{slug}/closing-ranks` (cutoffs).
- College names are matched against all 963 listed colleges: full names, short names, abbreviations
  (AFMC, CMC, KGMU, MAMC), "GMC Nagpur"-style acronym plus city. When a name fits several colleges
  (for example "AIIMS" or "JIPMER") the bot asks which one.
- Every college answer ends with the college page link and the date the data was checked.
- `/widget.js`: the chat window. `/`: a test page with the chat always on.
- CORS (only the site may call it), 20 questions per visitor per 10 minutes.
- `rag/build_index.py` builds the document index; Docker runs it on first start.

**Website repo** (heyitsk/brightPath): `website-repo-ai-counsellor.patch` in this folder.
Claude cannot push to that repo, so Kushagra applies it:

```bash
git checkout -b feat/ai-counsellor-test-widget
git am /path/to/website-repo-ai-counsellor.patch
```

It adds the `counsellor` and `counsellor-redis` containers (off unless switched on), a Caddy route
`https://api.mbbspathfinder.com/counsellor/`, and one script tag in the site that loads only when
`COUNSELLOR_WIDGET_URL` is set.

## Deploy on the VPS

1. Clone the counsellor next to the website repo, on the new branch:
   `git clone -b live-site-integration https://github.com/sufipvt/AI-COUNSELLOR ai-counsellor`
   (so the folders are `.../brightPath` and `.../ai-counsellor`).
2. Create `brightPath/deploy/counsellor.env`:
   ```
   GROQ_API_KEY=...
   GROQ_MODEL=openai/gpt-oss-20b
   ```
3. In `brightPath/deploy/.env` add:
   ```
   COMPOSE_PROFILES=counsellor
   COUNSELLOR_WIDGET_URL=https://api.mbbspathfinder.com/counsellor/widget.js
   ```
   (If monitoring is on, `COMPOSE_PROFILES=counsellor,monitoring`.)
4. Rebuild and start: `docker compose -f docker-compose.prod.yml --env-file .env up -d --build`.
   The first start downloads the models and builds the document index; give it a few minutes.
   It needs about 2 GB of RAM.
5. Check `https://api.mbbspathfinder.com/counsellor/health` says `ok`.

## Test it

- Open https://mbbspathfinder.com/?ai=1 once. The "Ask AI counsellor" button appears at the bottom
  right and stays on in that browser. Visitors never see it. `?ai=0` hides it again.
- Or open https://api.mbbspathfinder.com/counsellor/ (test page, chat always on).
- Good questions to try: "What is the fee at AIIMS Delhi?", "KGMU closing rank",
  "Is Kazan State Medical University listed in WDOMS?", "AIIMS fees" (should ask which AIIMS),
  "What is FMGL?", "What are the NEET UG eligibility rules?".

## To show it to everyone later

Change the script tag to `data-mode="all"` (in `frontend/src/root.tsx`) and rebuild the site.

## Known gaps

- Colleges that are not yet marked ready in the admin are not in the API, so the bot says it cannot
  find them.
- AIIMS and many other colleges have no closing ranks on file yet; the bot says so.
- The bot answers each question on its own (no memory of earlier messages yet).
