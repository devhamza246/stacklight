# Stacklight

**An AI team that answers from your documents, cites every answer, keeps the documents current, and tells you when it is not sure.**

Ask a question and a small team of agents retrieves the evidence, writes an answer using only those passages, and
checks every claim against its source before you see a word. If the documents do not contain the answer, it says so
and shows the closest sources instead of guessing. A Curator agent audits the knowledge base for conflicting and stale
pages and proposes exact fixes; a Drafter writes support and sales replies. Nothing is sent and nothing in the knowledge
base changes without a recorded human approval.

Setting up a server? Go to [Deploy on a new server](#deploy-on-a-new-server).

**Live demo: [stacklight.hamzacodes.dev](https://stacklight.hamzacodes.dev)** (no login; click **How it works** for a 30-second tour). It runs on a made-up company's docs, "sending" is simulated, the sample knowledge base resets every 6 hours, and a daily spend cap pauses it if it is overused.

![Cited answer with the source drawer open](docs/ui/screens/desktop-light-answer-drawer.png)

*A verified, cited answer; the citation opens the exact passage it came from. Screenshots in this README come from the
browser end-to-end run with a deterministic stubbed model (`make e2e-screens`), so the cost and latency figures in them
are stub values, not measurements of a real model.*

| When the answer is not in the documents | Agents propose, a human approves |
|---|---|
| ![Abstention](docs/ui/screens/desktop-light-abstain.png) | ![Approval queue with a conflict diff](docs/ui/screens/desktop-light-approval-diff.png) |
| It abstains, says why, and lists the closest sources (none of which answer the question). | The Curator found two pages that disagree on the refund window and proposes one exact edit. Nothing changes until you approve. |

<img src="docs/ui/screens/mobile-light-answer.png" alt="Mobile layout" width="240"> The same screen at phone width (Chat / Trace / Queue tabs).

## What it does

Seven agents share one knowledge base (a synthetic company handbook plus support tickets and an open-source project's docs, all in `corpus/`).

| Agent | Role |
|---|---|
| Orchestrator | Routes each request (answer, audit, draft), owns run state, retries a failed step once. |
| Ingestion | Parses, chunks, embeds and stores documents; unchanged files are skipped. The first corpus seed runs in the API process; the Celery worker is an optional batch-ingestion worker and is idle by default. |
| Retriever | Hybrid search (vector + keyword, merged with reciprocal rank fusion), then a cross-encoder rerank. |
| Answerer | Writes an answer from the retrieved passages only, with quotes; an answer without a valid citation is discarded. |
| Fact-checker | Checks each claim against its cited passage, scores faithfulness, and triggers abstention below 0.7. |
| Curator | Finds conflicting and stale documents and proposes an exact edit for each. |
| Drafter | Drafts a support or sales reply to a ticket from knowledge-base content, with citations; secrets in the ticket are redacted. |

**The invariant: every outbound reply and every knowledge-base change needs a human approval.** This is structural, not a
prompt instruction. Agent code cannot write to the knowledge base or "send" anything: the only thing an agent can
do is `propose()` a record into the approval service, which alone applies a change, and only after a human decision
is stored. A test parses the source of every module in `backend/app/agents/` with Python's `ast` module and fails on any
import, call or SQL-shaped string that could bypass the gate (database drivers, ingestion, the approval internals, `eval`/`exec`,
and so on). A second test fails if any module outside the ingestion pipeline, the approvals service and the scheduled demo reset writes to the documents tables.

## Architecture

```mermaid
flowchart LR
  UI["React app<br/>(chat, trace, approval queue)"] -- "POST /api/chat, /api/curate, /api/draft" --> API
  API -- "SSE: span, route, retrieved,<br/>verified, token, citation, abstain, done" --> UI
  subgraph API["FastAPI (one process)"]
    direction TB
    O["Orchestrator<br/>(LangGraph)"] --> R["Retriever<br/>hybrid + rerank"]
    R --> A["Answerer"] --> F["Fact-checker"]
    O --> C["Curator"]
    O --> D["Drafter"]
    C -- "propose" --> G
    D -- "propose" --> G
    G{{"Approval gate<br/>human decision required"}}
  end
  R --> PG[("Postgres + pgvector<br/>documents, chunks, spans,<br/>approvals, audit")]
  G -- "apply after approval" --> PG
  API -. "spans (OpenTelemetry)" .-> PG
  W["Celery worker<br/>(optional batch ingestion, off by default)"] --> PG
  W <--> RD[("Redis")]
  A & F & C & D -. "LiteLLM" .-> LLM["Any LLM provider<br/>(config: LLM_MODEL)"]
```

Two containers by default: `app` (API + the built React UI) and `postgres`, measured at about 770 MiB of RAM together after
seeding and one warm query. The Celery `worker` and its `redis` only start with `docker compose --profile batch up -d`;
nothing in the app needs them.

## Evidence

Retrieval quality of naive vector search versus the hybrid pipeline (vector + keyword + RRF + cross-encoder rerank), top-8,
measured by `evals/run.py` on the shipped corpus. These are the committed results in `evals/results/*.retrieval.json`;
no language model is involved in this table.

| Metric | Naive vector RAG | Hybrid + rerank |
|---|---|---|
| Hit rate@1 | 26.7% | 51.1% |
| Hit rate@3 | 68.9% | 86.7% |
| Hit rate@5 | 80.0% | 93.3% |
| Hit rate@8 | 86.7% | 93.3% |
| MRR | 0.496 | 0.681 |

53 questions (45 answerable), no model involved, dataset sha256 `d276614d8daf`, results recorded at code commit `136249cdb6bd` (the table is the output of `python evals/report.py`).

**Answer-level table**, from `make eval` with a live model (`claude-haiku-5-5`), on the same 53 questions. Both pipelines use
the same Answerer and Fact-checker; only retrieval differs.

| Metric | Naive vector RAG | Hybrid + rerank |
|---|---|---|
| Citation rate | 100.0% | 100.0% |
| Faithfulness (mean) | 0.969 | 0.965 |
| Abstention accuracy | 92.5% | 90.6% |
| Correct abstention (unanswerable) | 100.0% | 100.0% |
| Answer rate (answerable) | 91.1% | 88.9% |
| Mean cost / query | $0.0004 | $0.0005 |
| Mean latency / query | 3770 ms | 6762 ms |

Run at code commit `5e31d1bfcbf6`, dataset sha256 `d276614d8daf`. Read it honestly: hybrid + rerank retrieves better
(table above) but does **not** improve answer-level faithfulness or answer rate here, and it costs about 1.8x the latency
(the cross-encoder runs on CPU). Faithfulness is already near ceiling for both, and the differences between the two columns
are within what a 53-question set can resolve, so no claim is made that either pipeline answers better.

**Caveats, stated plainly.**
- The 53 questions (45 answerable, 8 unanswerable) were **drafted by Claude and have not yet been hand-checked by the
  author** (`evals/dataset.meta.json` has `"reviewed": false`). Treat the numbers as provisional until that review is done.
  The report prints a provisional note for as long as the flag is false.
- The corpus is small (81 documents) and synthetic, written for this demo. Retrieval on your own documents will differ.
- Hit rate and MRR say whether the right passage was retrieved; they do not say the final answer was right.

**What the metrics mean.** *Hit rate@k*: the share of answerable questions for which a gold passage is in the top k
retrieved chunks (a hit needs the right file and the exact gold snippet inside the chunk). *MRR*: mean of 1 / rank of the
first gold passage (0 when it is missing); higher is better, 1 is always first. Measured by `make eval`: *citation rate*
(answers with at least one valid citation), *faithfulness* (share of claims the Fact-checker finds supported), *abstention
accuracy* (answers when answerable, abstains when not), and mean cost and latency per query.

**Reproduce.**

```bash
make seed && make eval-retrieval     # the table above (needs the dev database; downloads two small models once)
make eval                            # adds the answer-level table; needs a provider key (e.g. ANTHROPIC_API_KEY) and LLM_MODEL in the environment
python evals/report.py               # re-render the table and the one-line summary from the committed JSON
```

Pinned for these results: embeddings `BAAI/bge-small-en-v1.5` (384 dimensions), reranker
`cross-encoder/ms-marco-MiniLM-L-6-v2`, dataset hash and git commit recorded in each results file. Answer-level runs also
record the LLM model, provider and temperature.

## Run it

```bash
cp .env.example .env
# edit .env: set a provider key and the matching LLM_MODEL (for example ANTHROPIC_API_KEY and claude-haiku-5-5)
docker compose up -d --build
```

Open <http://127.0.0.1:8780>. The first start downloads the two small models and seeds the synthetic "Quillbase" corpus
in the background (81 documents, about 1.5 minutes on the build machine; the status pill reads "Preparing the knowledge base..."
until it is ready). Later starts are immediate.

- **No key?** The app still loads and retrieval works, but a run fails cleanly with an "answer service isn't responding"
  banner and nothing is changed.
- **Swap the model** by changing `LLM_MODEL` to any [LiteLLM](https://docs.litellm.ai) model string and setting that
  provider's key (the compose file passes on Anthropic and OpenAI keys; add a line there for another provider). Cost per run is shown in the UI when LiteLLM has a price for the model, and "cost unknown" otherwise
  (unpriced models are charged a flat estimate against the spend cap so they cannot bypass it). Embeddings and the reranker run locally and are configurable too.
- **Loopback only by default** (`127.0.0.1:8780`). **There is no authentication.** Do not bind it to `0.0.0.0` or
  publish it without the safeguards below; anyone who can reach it can spend your LLM budget.
- **Running it for yourself, not as a public demo?** Whoever can reach the UI can approve KB edits: put your own auth in front (for example Cloudflare Access).
  Set `DEMO_RESET_INTERVAL_H=0` before loading your own documents; the scheduled reset deletes anything outside `corpus/`.

## Deploy on a new server

This is for the home server. To try the app on your own computer, use [Run it](#run-it).

### Quick steps

✅ = tested on an empty Docker machine on 2026-12-29. ⚠️ = not tested there. [What the test covered](#what-was-tested).

1. Do steps 0 to 8 of the [homelab server guide](https://github.com/devhamza246/homelab#set-up-a-new-server). They set up Docker, nginx and the tunnel. ⚠️
2. Get an API key: open [platform.claude.com](https://platform.claude.com/), then Settings, then API keys. Make a new key for this app and set a spend limit. ⚠️
3. Download the code. ✅
   ```bash
   cd /mnt/Data/Github
   git clone https://github.com/devhamza246/stacklight.git && cd stacklight
   ```
4. Create the settings file. This also makes a random database password. ✅
   ```bash
   cp .env.example .env && chmod 600 .env
   sed -i -e "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$(openssl rand -hex 24)/" \
     -e 's/^DAILY_SPEND_CAP_USD=.*/DAILY_SPEND_CAP_USD=2/' \
     -e 's/^RATE_LIMIT_PER_MIN=.*/RATE_LIMIT_PER_MIN=20/' \
     -e 's/^# TRUST_PROXY_HEADERS=.*/TRUST_PROXY_HEADERS=true/' .env
   ```
5. Run `nano .env` and paste your key after `ANTHROPIC_API_KEY=`. This is the only setting you fill in by hand. ⚠️
6. Connect the app to nginx. ✅
   ```bash
   cat > docker-compose.override.yml <<'Y'
   services:
     app:
       networks:
         stacklight: {}
         ingress_default:
           aliases: [stacklight-app]
   networks:
     ingress_default:
       external: true
   Y
   ```
7. Start the app. ✅
   ```bash
   ./deploy.sh
   ```
8. Check the app. The answer must contain `"documents":81` and `"kb_ready":true`. The first start takes a few minutes, so repeat the command until it does. ✅
   ```bash
   curl -s http://127.0.0.1:8780/api/status
   ```
9. Check the website. Open <https://stacklight.hamzacodes.dev> on a phone with mobile data and ask the example question. An answer with sources means that everything works. ⚠️

Something wrong? See [If a check fails](#if-a-check-fails). To update the app later, see [Later deploys](#later-deploys).

### Details: what the server needs

- About 800 MB of free memory (limits: 1 GB for the app, 768 MB for Postgres).
- About 3 GB of free disk for the image, more if the server builds it itself.
- Internet at the first start, to download two small models from Hugging Face. No account is needed.
- No other app.

### Details: settings

Both files from the quick steps, `.env` and `docker-compose.override.yml`, are ignored by git. Never commit them. "Default" is what you get when the line is missing.

**Required on a public server**

| Setting | Default | What it is |
|---|---|---|
| `ANTHROPIC_API_KEY` | empty | **Needed for answers.** Without it the site loads, but every question fails with "answer service isn't responding" |
| `POSTGRES_PASSWORD` | `stacklight` | **Change it before the first start.** Letters and digits only (`openssl rand -hex 24`). Postgres reads it only once, when the database is created. If you change it later, the app cannot log in |
| `TRUST_PROXY_HEADERS` | `false` | **`true` behind nginx and Cloudflare**, or all visitors share one rate limit. Keep `false` when there is no proxy in front |

Quick step 4 sets the last two. You fill in the first one.

**Optional.** Quick step 4 also sets `DAILY_SPEND_CAP_USD` to 2 and `RATE_LIMIT_PER_MIN` to 20. Leave the rest as it is.

| Setting | Default | What it is |
|---|---|---|
| `OPENAI_API_KEY` | empty | Only if `LLM_MODEL` is an OpenAI model. From platform.openai.com, API keys |
| `LLM_MODEL` | `claude-haiku-5-5` | The model that writes and checks answers |
| `STACKLIGHT_PORT` | `8780` | Port on the server itself |
| `STACKLIGHT_BIND` | `127.0.0.1` | Address for that port. Leave it: the app has no login |
| `DAILY_SPEND_CAP_USD` | `5` | The site pauses at this daily cost until midnight UTC |
| `UNKNOWN_COST_PER_RUN_USD` | `0.02` | Counted per run when the model's price is unknown |
| `LLM_MAX_OUTPUT_TOKENS` | `8000` | Longest reply per model call, thinking included |
| `RATE_LIMIT_PER_MIN` | `30` | Questions, audits, drafts and approvals per visitor per minute |
| `READ_LIMIT_PER_MIN` | `240` | Other API requests per visitor per minute |
| `MAX_STREAMS_PER_IP` | `4` | Open answer streams per visitor |
| `MAX_RUNS_PER_CLIENT` | `3` | Waiting and running questions per visitor |
| `MAX_PENDING_RUNS` | `12` | The same, for all visitors together |
| `MAX_CONCURRENT_RUNS` | `4` | Questions worked on at the same time |
| `RUN_TIMEOUT_S` | `120` | Seconds before a question is given up |
| `AUTO_SEED` | `true` | Load the sample documents at the first start |
| `DEMO_RESET_INTERVAL_H` | `6` | Hours between resets of the sample documents. **`0` before you load your own documents**: a reset deletes them |
| `DEMO_RESET_RETRY_S` | `60` | Seconds to wait when a reset finds questions still running |
| `EMBEDDING_MODEL`, `EMBEDDING_DIM` | `BAAI/bge-small-en-v1.5`, `384` | Search model and its vector size. They must match. The size is fixed when the database is created |
| `RERANKER_MODEL` | `cross-encoder/ms-marco-MiniLM-L-6-v2` | Model that sorts the search results |
| `POSTGRES_DATA_DIR` (in `deploy.env`) | Docker volume | Full path of the folder for the database files, for a faster disk. Stop the app and copy the files there first, otherwise it starts with an empty database |

**Not in `.env`**

- `backend/app/config.py` has a few more settings. The compose file does not pass them on, so they have no effect in `.env`.
- `deploy.env` is an optional second file. Its values win over `.env`. A new server does not need it. If the old server has one, copy it together with `.env`.
- `STACKLIGHT_IMAGE_MODE=build` goes in front of `./deploy.sh`. It builds the image on the server instead of downloading it. ⚠️
- `STACKLIGHT_IMAGE_TAG` is set by `deploy.sh`. Leave it out.

### Details: database and data

There is nothing to prepare and nothing to copy from the old server. At every start the app creates or updates its own tables
(`backend/app/migrations/`), and it loads the 81 sample documents when they are missing.

| Docker volume | Holds | If it is lost |
|---|---|---|
| `stacklight-demo_pgdata` | Documents, approvals, traces, spend history | Sample documents load again. Your own documents and the history are gone |
| `stacklight-demo_hf_cache` | The two models | Downloaded again |

Only if you loaded your own documents: copy `pgdata` as described in
[Bring data from the old server](https://github.com/devhamza246/homelab#bring-data-from-the-old-server), and use the old `POSTGRES_PASSWORD`. ⚠️

### Details: what `deploy.sh` does

It downloads the image that GitHub built and tested for this exact commit. Then it starts Postgres and the app, and waits until both are healthy.
If there is no such image, it builds one on the server, which is much slower ⚠️.

Do not use homelab's `scripts/deploy.sh` for this app. It ignores `.env` and `docker-compose.override.yml`.

### If a check fails

| You see | Do this |
|---|---|
| `deploy.sh` stops, or a container is not healthy | `docker compose -p stacklight-demo ps`, then read `docker compose -p stacklight-demo logs app` |
| `kb_error` is not `null` | Read the same log, then `docker compose -p stacklight-demo restart app` |
| "password authentication failed" in the log | `POSTGRES_PASSWORD` was changed after the first start. Put the old one back and run `./deploy.sh` |
| The website answers 502 | `docker-compose.override.yml` is missing. Do quick step 6, then `./deploy.sh` |
| "The answer service isn't responding" | The key in `.env` is missing or wrong. Fix it, then `./deploy.sh` |

To test nginx without the internet, run this on the server. `{"status":"ok"}` is good. ✅

```bash
curl -s --resolve stacklight.hamzacodes.dev:443:<LAN_IP> https://stacklight.hamzacodes.dev/health
```

nginx already knows this site: the file is `services/ingress/nginx/conf.d/stacklight.conf` in homelab. The tunnel route is homelab step 8.

### Later deploys

✅ Nothing deploys by itself. Merge, wait until CI on `main` is green, then:

```bash
cd /mnt/Data/Github/stacklight && git pull --ff-only && ./deploy.sh
```

- Before CI is done there is no image yet, and the script starts a slow build on the server.
- After a change in `.env`, run `./deploy.sh` again.
- Questions that are running during a deploy are lost.

### Rollback

✅ Go back to an older version:

```bash
git log --oneline -10 main        # find the last good commit
git checkout <commit> && ./deploy.sh
```

Return to the newest version with `git checkout main && ./deploy.sh`.

- Images exist for commits on `main` since 2026-12-20. For older ones the script builds.
- A rollback does **not** undo database changes or approved edits. The database changes so far only add tables and columns, so older versions keep working.

### What was tested

On 2026-12-29 the quick steps marked ✅, a later deploy, a rollback and the nginx check ran on an empty Docker machine. The test used a random
password, no model key and a test certificate for nginx. The two search models were downloaded beforehand.

## Safety for a public demo

Because anyone can click Approve on an open instance:

- **Send is simulated.** An approved reply is logged to the audit trail; nothing leaves the system.
- **The knowledge base resets on a schedule** (every 6 hours by default): the shipped corpus is restored and approvals, audit rows and run records are cleared.
- **Per-IP rate limits** (`RATE_LIMIT_PER_MIN`) on chat, audit, draft and approval decisions, and a cap on concurrent streams per IP; the number of queued runs is also bounded.
- **Per-visitor run limit** (`MAX_RUNS_PER_CLIENT`): one visitor can only hold a few queued or running runs, so nobody can fill the queue alone. Reads of `/api/*` have their own, higher limit (`READ_LIMIT_PER_MIN`).
- **Secrets and personal data are redacted before anything is stored**, and a run's working state is deleted when the run ends.
- **Daily spend cap** (`DAILY_SPEND_CAP_USD`): when reached, the demo switches to a "demo paused" notice until the next UTC midnight.
- **Cost is shown per run** and today's spend against the cap is in the header.
- Approval records are still stored, to show the gate working.
- **Drafts are public.** `GET /api/approvals` shows every visitor's (redacted) draft ticket text to everyone until the next reset; the draft box says so.
- Approval decisions are refused (HTTP 503 "resetting") while a scheduled reset is running.

Deployment on the home server: [Deploy on a new server](#deploy-on-a-new-server). Another host with its own Cloudflare Tunnel, and day-to-day operation: [docs/deploy.md](docs/deploy.md).

## Design decisions and trade-offs

- **Hybrid retrieval, reranked.** Vector search catches paraphrases, keyword search catches exact terms (plan names, error codes), reciprocal rank fusion merges them without tuning score scales, and a small CPU cross-encoder reorders the shortlist. Adds some CPU time per query, needs no paid API, and is fully reproducible.
- **Abstention is built in.** The Answerer never calls the model with nothing retrieved, discards answers without a valid citation, and the Fact-checker abstains below 0.7 faithfulness. A retrieval-score floor exists as a setting but is **disabled**: it has not been calibrated against real-model runs.
- **Verified before streaming.** The model's answer is checked first and the verified text is then replayed to the browser word by word. The UI never shows unverified text; the cost is that nothing appears until the check finishes (the UI shows "Verifying sources..." with the trace advancing).
- **Tracing in Postgres.** Every agent step is an OpenTelemetry-style span stored in the app's own Postgres and shown in the in-app trace panel with per-step cost and latency. A self-hosted Langfuse would need ClickHouse, MinIO and more containers, and its UI would sit outside the demo screen.
- **Model text is rendered as plain text.** Answers, finding summaries, drafts and diff lines are shown through text nodes only; bold and citation chips are produced by the app from structured data.
- **Runs and SSE live in the API process.** Simple and enough for a demo; the consequence is a single API worker (no horizontal scaling, and a restart drops in-flight runs). Moving run state to Redis is the obvious next step.
- **One SPA, no separate frontend server.** React + TypeScript built with Vite and served by FastAPI; fonts are self-hosted.

## Honest limitations

- The eval dataset is unreviewed (drafted by Claude) and small (53 questions, 8 unanswerable), so the answer-level numbers are provisional and the two pipelines are not statistically separable on them.
- The Curator, Drafter and answer path were exercised against deterministic stub models in tests and in the browser. Only the answer path (Answerer and Fact-checker) has been measured against a live model (the table above); the Curator and Drafter have **not**. Expect to tune prompts and the 0.7 threshold once you measure.
- Single API worker; no authentication or multi-tenancy by design; the "send" is simulated.
- The corpus is synthetic (plus unmodified Commander.js docs, MIT, see `corpus/LICENSES.md`); keyword search is English only.
- Python and Node dependencies are locked (`backend/requirements.lock` with hashes, `frontend/package-lock.json`), but the Docker base images are not pinned by digest.
- The Curator's stale cutoff is computed from today's date, so its stale findings on the fixed-date corpus will change as time passes.
- The Curator only reports conflicts it finds among the top candidate pairs per audit (capped), and a rejected finding can be proposed again on the next audit.

## What was verified, and how

- Backend unit and integration tests against a real Postgres + pgvector: 385 pass (13 slow model tests and the browser tests are deselected by default).
- Frontend: TypeScript typecheck and component tests (Vitest): 103 tests pass, typecheck clean.
- Browser end-to-end (Playwright, real app and real database, deterministic stubbed model): 7 pass (4 screenshot-capture tests only run with `make e2e-screens`), including the 30-second demo script and light/dark, desktop/phone screenshots.
- Cold start from a clean clone with `docker compose up`: all containers healthy, 81 documents seeded automatically in about 1.5 minutes, about 1 GB RAM, no re-seed or model re-download on restart.
- CI (`.github/workflows/ci.yml`) runs all three suites on every pull request, then builds and scans the image. Only a commit that passed is published.
- Not verified: the Curator and Drafter against a live model.

## Repo map

```
backend/app/agents/      the agents (Orchestrator, Retriever glue, Answerer, Fact-checker, Curator, Drafter)
backend/app/approvals/   the approval gate: propose, decide, apply, simulated send, audit
backend/app/retrieval/   vector, keyword, RRF fusion, rerank
backend/app/ingestion/   parse, chunk, embed, store
backend/app/safety/      rate limits, spend cap, scheduled demo reset
backend/app/tracing/     spans, cost accounting, SSE pubsub
backend/app/api/         FastAPI routes, run manager, static serving
backend/tests/           tests (e2e/ holds the browser tests and the stub-model server)
frontend/                React + TypeScript SPA (Vite)
corpus/                  synthetic handbook, tickets, open-source docs; generator and licences
evals/                   dataset, metrics, runner, report, committed results
docs/                    design mockups and tokens, UI screenshots, demo script, deployment notes
```

## Development

```bash
make test           # backend tests (starts the dev Postgres + Redis on 127.0.0.1:15432 / 16379)
make web-test       # frontend tests (Node runs in Docker only)
make web-typecheck  # TypeScript check
make e2e            # builds the UI, runs the browser tests against the real app with a stubbed model
make e2e-screens    # same, and rewrites docs/ui/screens/*.png
make lock           # refresh the pinned Python dependencies (needs uv)
make seed           # load the corpus into the dev database
make eval-retrieval # retrieval-only eval (no key)    |  make eval   # full eval (key + LLM_MODEL)
```

Backend: Python 3.12+ in `backend/.venv` (`pip install --require-hashes -r backend/requirements-dev.lock`, then `pip install --no-deps -e backend`).

Demo recording plan: [docs/demo-script.md](docs/demo-script.md). UI design notes and known
deviations from the mockups: [docs/design/README.md](docs/design/README.md).

License: MIT (see `LICENSE`). Third-party corpus documents keep their own licenses, see `corpus/LICENSES.md`.

---

More on how Stacklight was designed and what it does: [Stacklight project write-up on hamzacodes.dev](https://hamzacodes.dev/projects/stacklight).

Built by Hamza Hameed, Python backend & AI engineer in Lahore - [hamzacodes.dev](https://hamzacodes.dev)
