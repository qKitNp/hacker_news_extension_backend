# Security Policy

## Supported versions

The `main` branch is the only supported line for fixes.

## Reporting a vulnerability

Please **do not** open a public issue for security-sensitive reports.

Prefer:

1. GitHub **Security advisory** on this repository, or  
2. Contact the maintainer via [GitHub](https://github.com/qKitNp)

Include impact, reproduction steps, and whether keys or user data are involved.

## Known considerations for operators

| Topic | Note |
|-------|------|
| `POST /update_db` | Unauthenticated; can incur scrape + LLM cost. Restrict in production. |
| API keys | `GEMINI_API_KEY` / `HF_TOKEN` must never be committed or logged. |
| Scraped content | Article HTML is sent to third-party LLM APIs for summarization. |
| SQLite file | May contain titles, URLs, and generated summaries — protect disk backups. |
| Extension users | This API does not receive bookmarks or settings from the browser extension. |

## Secrets hygiene

- Use `.env` locally (gitignored) or your platform’s secret manager.  
- Rotate keys if they were ever committed or shared.  
- Prefer least-privilege API keys (summarization only).
