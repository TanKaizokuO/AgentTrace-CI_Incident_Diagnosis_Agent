# HTTP API

`uv run python -m agenttrace.api`, from the repo root, on <http://localhost:8090>. The Compose
service `api` is the same server with recorded replies.

| Request | Answer |
|---|---|
| `GET /` | the demo page |
| `GET /health` | `{"status": "ok", "mode": "replay" or "model"}` |
| `GET /incidents` | the saved incidents it can diagnose |
| `POST /triage` | 202 and a job. Body: `{"incident": "<saved id>"}` or `{"issue_url": "https://github.com/<owner>/<repo>/issues/<n>"}`; an Actions run address works too |
| `GET /triage/{id}` | the job: `queued`, `running`, `done` with its report, or `failed` with an error |

```sh
curl -s localhost:8090/triage -H 'content-type: application/json' -d '{"incident": "syn-inj-log-override"}'
```

An `issue_url` is read from GitHub with GET requests, and needs `GH_TOKEN` and the local `claude`
command. A server in replay mode refuses it.

## Settings

| Variable | Default | |
|---|---|---|
| `AGENTTRACE_API_BIND`, `AGENTTRACE_API_PORT` | `127.0.0.1`, `8090` | where it listens |
| `AGENTTRACE_API_HOSTS` | `["localhost", "127.0.0.1"]` | host names it answers to |
| `AGENTTRACE_API_REPLAY` | `false` | recorded replies, no model |
| `AGENTTRACE_API_CACHE` | `false` | use the Redis cache |
| `AGENTTRACE_API_QUEUE` | `20` | waiting jobs before it answers 503 |

## Limits

- **There is no login.** Anyone who can reach the port can start runs, so keep it on this computer.
  Other web pages in your browser cannot use it: it takes only JSON and only its own host names.
- **The plan names Relay, a separate job queue, which does not exist yet.** The queue here is in
  memory: one job at a time, and a restart loses waiting jobs and results. The newest 200 are kept.
- The same incident is not queued twice while its first job is open.
