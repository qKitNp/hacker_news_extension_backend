# Contributing

Thanks for improving the Hacker Space summarizer backend.

## Ground rules

1. **No secrets in git** — keys only via `.env` / deployment secrets.
2. **Keep the extension contract stable** — `GET /latest_summaries` shape is consumed by the Chrome extension.
3. **Be gentle on the network** — rate limits, timeouts, and User-Agent already exist; don’t remove them without a plan.
4. **Prefer small PRs** with a clear “why”.

## Branch protection

`main` is protected (no force-push, no branch deletion). Prefer pull requests for external contributions. Maintainers may push with admin bypass when needed.

## Setup

See [README.md](./README.md#quick-start).

```bash
cp .env.example .env   # add your keys
uv sync
mkdir -p database
uv run fastapi dev main.py --port 8080
```

## Before you open a PR

- [ ] Runs locally with `uv run fastapi dev main.py`
- [ ] `/latest_summaries` still returns a list of public story objects
- [ ] No new hardcoded API keys or absolute machine paths
- [ ] `uv.lock` updated if dependencies changed (`uv lock` / `uv add …`)
- [ ] Docs updated if you changed env vars, routes, or deploy steps

## Suggested test checklist

```bash
curl -s http://127.0.0.1:8080/ | jq
curl -s 'http://127.0.0.1:8080/latest_summaries?limit=2' | jq 'length'
curl -s http://127.0.0.1:8080/status | jq '.summarized_count,.running'
```

Manual scrape smoke (optional):

```bash
uv run python test_timeout.py
```

## Architecture touchpoints

| File | Change when… |
|------|----------------|
| `main.py` | Routes, freshness windows, updater loop |
| `helpers.py` | HN fetch, scrape, which summarizer is called |
| `story_summarize.py` | Models / providers / prompts |
| `db_models.py` | Persisted columns |
| `Dockerfile` | Runtime image |

## Security

If you discover a vulnerability (especially around unauthenticated `POST /update_db` or key leakage), please open a private security advisory or contact the maintainer via GitHub rather than filing a public issue with exploit details.
