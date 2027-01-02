# AI counsellor on mbbspathfinder.com

Live since 31 Dec 2026 in test mode: the chat button shows only in a browser that opened the site once
with `?ai=1` (`?ai=0` hides it). Served at https://api.mbbspathfinder.com/counsellor/
(health: `/counsellor/health`).

## Settings (deploy/counsellor.env on the VPS)

```
GROQ_API_KEY=...
GROQ_MODEL=openai/gpt-oss-20b
COUNSELLOR_ADMIN_KEY=<a long random password for the staff page>
CHAT_DAILY_LIMIT=500
```

`deploy/.env`: `COMPOSE_PROFILES=counsellor` (plus `,monitoring` if used) and
`COUNSELLOR_WIDGET_URL=https://api.mbbspathfinder.com/counsellor/widget.js`.

## Updating the chatbot

After `website-build-from-github.patch` is merged in the website repo, every normal redeploy builds the
chatbot from this repo's `main` branch on GitHub. Before that, run `git pull` in the server's
`ai-counsellor` folder (switched to `main`) and redeploy.

## Staff page

`https://api.mbbspathfinder.com/counsellor/admin/conversations`: sign in with COUNSELLOR_ADMIN_KEY
(the password is never put in the address; staff stay signed in for 12 hours). Shows every question
and answer of the last 90 days (phone numbers and emails hidden), today's count against the daily cap,
and a filter for chats sent to a counsellor. Chats older than 90 days are deleted from Redis.

## Limits

- 20 questions per visitor per 10 minutes (`CHAT_RATE_LIMIT`).
- `CHAT_DAILY_LIMIT` questions per day for the whole site.

## Going public

In the website repo, `frontend/src/root.tsx`: add `data-mode="all"` to the counsellor script tag, then
redeploy. The TEST label goes away and every visitor sees the button.
