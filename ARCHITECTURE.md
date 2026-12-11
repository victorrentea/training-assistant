# Architecture Reference

> Current runtime architecture for this repository as of 2026-04-09.
> This document is intentionally grounded in the code that runs today, not older plans or retired modules.

For product goals, workflow rules, and operational conventions, see [CLAUDE.md](CLAUDE.md).

## Table of Contents

- [Reality Today](#reality-today)
- [C1 - System Context](#c1---system-context)
- [C2 - Runtime Containers](#c2---runtime-containers)
- [C3 - Railway Backend](#c3---railway-backend)
- [C3 - Training Daemon and Local Host Runtime](#c3---training-daemon-and-local-host-runtime)
- [Frontend Surfaces](#frontend-surfaces)
- [State and Persistence](#state-and-persistence)
- [Key Runtime Flows](#key-runtime-flows)
- [Sequence Diagrams](#sequence-diagrams)
  - [Session Lifecycle and Recovery](#session-lifecycle-and-recovery)
  - [Participant Join and Geolocation](#participant-join-and-geolocation)
  - [Quiz](#quiz)
  - [Q&A and Word Cloud](#qa-and-word-cloud)
  - [Code Review and Debate](#code-review-and-debate)
  - [Slides Cache and Follow Trainer](#slides-cache-and-follow-trainer)
  - [Participant-to-Host Inputs and Emoji](#participant-to-host-inputs-and-emoji)
  - [Activity, Summary, and Leaderboard](#activity-summary-and-leaderboard)
- [Practical Implications](#practical-implications)

---

## Reality Today

- Participant traffic is served from Railway. The participant journey is `landing.html` -> `/{session_id}` -> session-scoped REST and WebSocket calls.
- The host control plane is daemon-first. `python3 -m daemon` starts a local host panel at `http://127.0.0.1:1234/host`, serves the same static host assets there, mounts most live feature routers locally, and proxies the rest to Railway.
- Railway is now a thin session-aware bridge: page serving, session validation, browser WebSockets, daemon WebSocket, slide cache/downloads, temporary file uploads, and daemon-driven static sync.
- Most live workshop behavior lives in the daemon: session lifecycle, participant and host snapshots, quiz/word cloud/Q&A/code review/debate state, the queue of pre-written quiz questions, slide orchestration, upload handoff, opened-file GitHub link resolution, and local persistence.
- There is no standalone database in the current runtime. Railway keeps in-memory state plus temp files; the daemon persists session files on disk.
- Summary publication is currently file-driven, with `ai-summary.md` as the primary current path while legacy/fallback summary content can still exist in the session folder. Claude (the trainer's subscription, via headless `claude -p` in `daemon/llm/claude_cli.py`) is used only for debate cleanup and code-review smart paste; quiz questions arrive pre-written.

---

## C1 - System Context

```plantuml
@startuml C1_SystemContext
!include <C4/C4_Context>

title Workshop Live Interaction Tool - C1 System Context
LAYOUT_WITH_LEGEND()

Person(host, "Host", "Runs the workshop and controls the live session.")
Person(participant, "Participant", "Joins from a browser and interacts live.")
Person(fx_holder, "Trusted Person", "Holds a secret FX link the host handed out; not a joined workshop participant.")

System(workshop, "Workshop Live Interaction Tool", "Session-aware audience interaction tool for workshops and talks.")

System_Ext(claude_api, "Claude (subscription, via claude -p)", "Used by the daemon for debate cleanup and smart paste.")
System_Ext(macos_addons, "victor-mac", "Local Mac helper exposing slide events and overlay/session notifications over WebSocket.")
System_Ext(nominatim, "Nominatim", "Optional reverse geocoding for participant location sharing.")
System_Ext(google_drive, "Google Drive", "Source of slide PDF exports that Railway caches for participants.")

Rel(host, workshop, "Controls sessions, activities, slides, and participant state", "Browser + localhost daemon")
Rel(participant, workshop, "Votes, reacts, uploads, follows slides, reads notes/key points", "HTTPS / WSS")
Rel(fx_holder, workshop, "Opens the secret /fx/<token> link and fires a soundboard tile", "HTTPS")

Rel(workshop, claude_api, "Debate AI cleanup and code-review smart paste", "claude -p")
Rel(workshop, macos_addons, "Receives slide events; sends emoji and session notifications", "Local WSS")
Rel(workshop, macos_addons, "Presses soundboard tiles for the FX link", "Local HTTP")
Rel(participant, nominatim, "Shares optional location", "HTTPS")
Rel(workshop, google_drive, "Downloads slide PDFs into Railway cache", "HTTPS")
@enduml
```

---

## C2 - Runtime Containers

```plantuml
@startuml C2_Containers
!include <C4/C4_Container>

title Workshop Live Interaction Tool - C2 Containers
LAYOUT_LEFT_RIGHT()

Person(host, "Host")
Person(participant, "Participant")
Person(fx_holder, "Trusted Person", "Holds a secret FX link; not a joined participant.")

System_Boundary(workshop, "Workshop Tool") {
    Container(participant_spa, "Participant SPA", "Vanilla HTML/CSS/JS served by Railway", "Join flow, participant UI, slides dock, notes/key points, uploads, emoji, live updates.")
    Container(host_spa, "Host SPA", "Vanilla HTML/CSS/JS served by the daemon host server", "Session creation/resume and live control panel.")
    Container(railway_backend, "Railway Backend", "FastAPI on Railway", "Session validation, browser/daemon WebSockets, slide cache, temporary uploads, static sync endpoints, public participant pages.")
    Container(training_daemon, "Training Daemon", "Python CLI with embedded FastAPI", "Local host control plane, state ownership, persistence, debate/slides jobs, Railway bridge.")
}

System_Ext(macos_addons, "victor-mac", "Local WebSocket bridge for slide and overlay events.")
System_Ext(claude_api, "Claude (subscription, via claude -p)", "LLM used by the daemon.")
System_Ext(nominatim, "Nominatim", "Optional client-side reverse geocoding.")
System_Ext(google_drive, "Google Drive", "Slide PDF origin.")
System_Ext(host_files, "Host session files", "Session folders, normalized transcripts, ai-summary.md, uploaded files, slide manifests.")
System_Ext(local_rag, "Local ChromaDB store", "~/.workshop-rag/chroma")

Rel(participant, participant_spa, "Uses", "Browser")
Rel(participant_spa, railway_backend, "Session-scoped REST + WebSocket", "HTTPS / WSS")
Rel(participant_spa, nominatim, "Reverse geocodes GPS to city/country", "HTTPS")

Rel(host, host_spa, "Uses", "Browser")
Rel(host_spa, training_daemon, "Host REST + proxied WebSocket", "HTTP / WSS on 127.0.0.1:1234")

Rel(fx_holder, railway_backend, "Opens /fx/<token>, session-independent, unauthenticated at Railway", "HTTPS")

Rel(training_daemon, railway_backend, "Daemon WS, host-auth REST, static sync, upload handoff", "WSS /ws/daemon + HTTPS")
Rel(training_daemon, claude_api, "Debate cleanup and code-review smart paste", "claude -p")
Rel(training_daemon, macos_addons, "Receives slide events; sends emoji/session notifications", "Local WSS")
Rel(training_daemon, macos_addons, "Presses FX soundboard tiles; reads the live tile catalog", "Local HTTP :55123")
Rel(training_daemon, host_files, "Reads and writes session files", "Local filesystem")
Rel(training_daemon, local_rag, "Indexes local materials in the background", "Local filesystem")

Rel(railway_backend, google_drive, "Downloads slide PDFs into cache", "HTTPS")
@enduml
```

### Container split

| Container | Primary entrypoint | What it owns |
| --- | --- | --- |
| Participant SPA | [`static/landing.html`](static/landing.html), [`static/participant.html`](static/participant.html), [`static/participant.js`](static/participant.js) | Participant join flow and live UI rendered from Railway paths such as `/{session_id}` and `/{session_id}/api/*`. |
| Host SPA | [`static/host-landing.html`](static/host-landing.html), [`static/host-landing.js`](static/host-landing.js), [`static/host.html`](static/host.html), [`static/host.js`](static/host.js) | Host-only session creation/resume and live admin UI. The daemon advertises the local entrypoint `http://127.0.0.1:1234/host`. |
| Railway Backend | [`railway/app.py`](railway/app.py) | Session gating, browser and daemon WebSockets, slide cache/download serving, temporary uploads, public notes/key-points endpoints, and daemon-driven static file sync. |
| Training Daemon | [`daemon/__main__.py`](daemon/__main__.py) | Embedded host FastAPI server, feature state machines, session persistence, LLM jobs, addons bridge, upload handoff, and Railway bridge. |

---

## C3 - Railway Backend

```plantuml
@startuml C3_RailwayBackend
!include <C4/C4_Component>

title Railway Backend - C3 Component Diagram
LAYOUT_WITH_LEGEND()

Container_Ext(participant_spa, "Participant SPA", "Vanilla JS in participant browser")
Container_Ext(host_spa, "Host SPA", "Vanilla JS in host browser")
Container_Ext(training_daemon, "Training Daemon", "Local Python daemon")
Container_Ext(fx_holder_browser, "Trusted Person's browser", "Opens the secret /fx/<token> link")
System_Ext(google_drive, "Google Drive", "Slide PDF source")

Container_Boundary(railway, "Railway Backend") {
    Component(app, "railway/app.py", "Bootstrap", "Registers root routes first, session-scoped host routes, and catch-all participant routes last.")
    Component(core, "railway/shared/*", "Core runtime services", "AppState, auth, session guard/registry, metrics, participant-count fan-out, version helpers.")
    Component(ws, "railway/features/ws/*", "WebSocket bridge", "Daemon auth, session-scoped browser connections, broadcast fan-out, proxy response handling.")
    Component(pages, "railway/features/pages/router.py", "Page routes", "Serves landing, participant, notes, quiz history, and host static pages.")
    Component(notes, "railway/features/session/notes_router.py", "Public notes/key points", "Session-scoped `/{session_id}/api/summary` and `/{session_id}/api/notes`.")
    Component(slides, "railway/features/slides/*", "Slides cache and file serving", "Public slide catalog, cache status fan-out, `/tmp/slides-cache`, upload/invalidate helpers.")
    Component(uploads, "railway/features/upload/router.py", "Temporary file upload bridge", "Streams uploads into `.server-data/uploads`, lets the daemon fetch and ack them.")
    Component(proxy, "railway/features/ws/proxy_bridge.py", "Participant REST proxy", "Forwards `/{session_id}/api/participant/*` calls to the daemon over `/ws/daemon`.")
    Component(internal, "railway/features/internal/router.py", "Static sync endpoints", "Allows the daemon to upload/delete files under `static/`.")
    Component(fx, "railway/features/fx/router.py", "Public FX relay", "Regex-guarded, session-independent relay of `/fx/<token>[/info|/fire]` to the daemon's `/api/participant/fx/*`. No token check and no state here — the daemon owns both.")
}

Rel(participant_spa, pages, "Loads participant pages", "HTTPS")
Rel(participant_spa, ws, "Connects with `/ws/{session_id}/{participant_id}`", "WSS")
Rel(participant_spa, proxy, "Calls `/{session_id}/api/participant/*`", "HTTPS")
Rel(participant_spa, notes, "Reads public notes and key points", "HTTPS")
Rel(participant_spa, slides, "Reads slide catalog/check/download endpoints", "HTTPS")
Rel(participant_spa, uploads, "Uploads participant files", "HTTPS")

Rel(host_spa, pages, "Same host static files also mounted remotely", "HTTPS")

Rel(fx_holder_browser, fx, "Loads the FX page, polls /info, posts /fire", "HTTPS")

Rel(training_daemon, ws, "Connects as `/ws/daemon`", "WSS")
Rel(training_daemon, uploads, "Downloads temp files and acks them", "HTTPS")
Rel(training_daemon, internal, "Syncs `static/` changes to Railway", "HTTPS")
Rel(training_daemon, slides, "Uses upload/invalidate helpers", "HTTPS")

Rel(ws, core, "Tracks participants, host, daemon, session id")
Rel(pages, core, "Reads host cookie/session state")
Rel(notes, core, "Reads in-memory notes and summary state")
Rel(slides, core, "Reads slides list/current slide/cache status")
Rel(uploads, core, "Associates uploads with connected participants")
Rel(proxy, ws, "Uses daemon WS for request/response correlation")
Rel(fx, proxy, "Reuses the same proxy_to_daemon() call, with no session_id in the path")

Rel(slides, google_drive, "Downloads PDF exports on cache miss", "HTTPS")
@enduml
```

### What Railway does today

- [`railway/app.py`](railway/app.py) is intentionally small. It mounts only the page routers, the daemon/browser WebSocket routers, slides, uploads, internal static-sync routes, public notes/key-points routes, and status/session helpers.
- Browser WebSockets are session-scoped: `"/ws/{session_id}/{participant_id}"` for participants and host, plus `"/ws/daemon"` for the daemon.
- Participant REST commands do not execute business logic inside Railway. They are forwarded by [`railway/features/ws/proxy_bridge.py`](railway/features/ws/proxy_bridge.py) to the daemon over the daemon WebSocket and resolved by a correlation-id response path.
- [`railway/features/fx/router.py`](railway/features/fx/router.py) is a second public entry point, reusing that same `proxy_to_daemon()` plumbing but registered outside `require_active_session`: `/fx/{path}` (path pinned by regex to a token plus an optional `/info` or `/fire`) relays straight to the daemon's `/api/participant/fx/*`, with no `session_id` in the URL and no daemon-active check — the link must keep working even when no session is running. Railway checks no token itself; a bad or unknown token still reaches the daemon, which answers with a flat 404 (`secrets.compare_digest`).
- Railway state is in-memory only. [`railway/shared/state.py`](railway/shared/state.py) tracks connections, session metadata, slide cache status, temporary uploads, and a few mirrored UI fields.
- Current Railway runtime files are:
  - `.server-data/uploads` for temporary participant uploads waiting for daemon pickup
  - `/tmp/slides-cache` for cached Google Drive PDFs
  - `static/version.js` and `static/deploy-info.json`, stamped at startup
- There is no current SQLite or server-side domain database in the Railway runtime.

---

## C3 - Training Daemon and Local Host Runtime

```plantuml
@startuml C3_TrainingDaemon
!include <C4/C4_Component>

title Training Daemon - C3 Component Diagram
LAYOUT_WITH_LEGEND()

Container_Ext(host_spa, "Host SPA", "Vanilla JS served from localhost")
Container_Ext(railway_backend, "Railway Backend", "FastAPI on Railway")
System_Ext(claude_api, "Claude (subscription, via claude -p)", "LLM")
System_Ext(macos_addons, "victor-mac", "Local WebSocket bridge")
ContainerDb_Ext(host_files, "Host session files", "SESSIONS_FOLDER, normalized transcripts, ai-summary.md, uploads")
ContainerDb_Ext(local_rag, "Local ChromaDB store", "~/.workshop-rag/chroma")

Container_Boundary(daemon_pkg, "Training Daemon") {
    Component(main, "daemon/__main__.py", "Orchestrator", "Starts lock/heartbeat, local host server, daemon WS client, slides runner, addons bridge, and the 1-second main loop.")
    Component(host_server, "daemon/host_server.py", "Embedded host FastAPI", "Serves `/host`, mounts local feature routers, and proxies remaining HTTP/WS traffic to Railway.")
    Component(feature_routes, "participant|quiz|wordcloud|qa|codereview|debate|activity|misc|slides|session|leaderboard|fx routers", "Local application API", "Authoritative feature mutations for host actions and participant REST commands.")
    Component(host_state, "daemon/host_state_router.py", "Host snapshot builder", "Builds the full host `state` payload from local state singletons and session files.")
    Component(state_singletons, "*state.py modules", "Runtime state", "participant_state, quiz_state, qa_state, wordcloud_state, codereview_state, debate_state, misc_state, leaderboard_state, session stack.")
    Component(railway_bridge, "daemon/ws_client.py + daemon/proxy_handler.py + daemon/ws_publish.py", "Railway bridge", "Persistent `/ws/daemon` client, write-back event transport, typed broadcasts/send_to_host, static sync triggers.")
    Component(session_state, "daemon/session_state.py", "Disk persistence", "Persists `global-state.json`, `session-state.json`, session metadata, key points, slide manifests, and uploads.")
    Component(quiz, "daemon/quiz/* + daemon/quiz_queue/*", "Quiz", "Holds the queue of pre-written questions the host fires one at a time, plus the live quiz; no LLM.")
    Component(smart_paste, "daemon/codereview/router.py", "Code-review smart paste", "Claude call that extracts a code snippet and language from pasted LLM output.")
    Component(debate_ai, "daemon/debate/ai_cleanup.py + daemon/llm/*", "Debate AI cleanup", "Claude-backed argument dedupe/cleanup/new suggestions.")
    Component(summary, "daemon/summary/loop.py", "Summary sync", "Reads `ai-summary.md`, rewrites key points, and republishes them.")
    Component(slides, "daemon/slides/* + daemon/upload.py", "Slides and upload pipeline", "Catalog loading, Railway cache checks, PDF invalidation, participant upload handoff.")
    Component(addons_bridge, "daemon/addon_bridge_client.py", "Local addons bridge", "Receives slide events and forwards emoji/session_started/session_ended messages.")
    Component(effects_client, "daemon/effects_client.py", "Soundboard HTTP client", "A second, HTTP-shaped edge to the Mac apps: presses tiles, fetches the live 91-tile catalog, and pings liveness on `http://127.0.0.1:55123` (Victor Mac, which itself proxies to Victor Effects on `:55124`). Best-effort; never raises into a request handler.")
    Component(static_sync, "daemon/static_sync.py", "Static sync", "Diffs local `static/` against Railway and uploads/deletes changed files.")
}

Rel(host_spa, host_server, "Loads host pages and calls host APIs", "HTTP / WSS on 127.0.0.1:1234")

Rel(main, host_server, "Starts embedded Uvicorn thread")
Rel(main, railway_bridge, "Starts daemon WS and drains incoming work")
Rel(main, session_state, "Loads/saves global and per-session files")
Rel(feature_routes, debate_ai, "Triggers debate cleanup")
Rel(feature_routes, quiz, "Queues and fires quiz questions")
Rel(feature_routes, smart_paste, "Triggers smart-paste extraction")
Rel(main, summary, "Triggers summary republish from `ai-summary.md`")
Rel(main, slides, "Starts slides runner and slide-related jobs")
Rel(main, addons_bridge, "Starts local WebSocket bridge client")
Rel(main, static_sync, "Handles Railway `sync_files` work")

Rel(host_server, feature_routes, "Local routes are mounted before catch-all proxy")
Rel(host_server, host_state, "Serves `/api/{session_id}/host/state`")
Rel(feature_routes, state_singletons, "Mutates daemon-owned live state")
Rel(host_state, state_singletons, "Reads current feature state")
Rel(feature_routes, railway_bridge, "Emits broadcast/send_to_host write-back events")
Rel(feature_routes, effects_client, "Presses FX tiles and reads the live catalog")

Rel(session_state, host_files, "Reads and writes persisted session files", "Local filesystem")
Rel(summary, host_files, "Reads `ai-summary.md` and writes key points", "Local filesystem")
Rel(slides, host_files, "Reads catalogs/manifests and stores uploads", "Local filesystem")
Rel(main, local_rag, "Indexes local workshop materials in the background")

Rel(railway_bridge, railway_backend, "Daemon WS, static sync, upload handoff, slide cache coordination", "WSS /ws/daemon + HTTPS")
Rel(debate_ai, claude_api, "Debate cleanup", "claude -p")
Rel(smart_paste, claude_api, "Code/language extraction", "claude -p")
Rel(addons_bridge, macos_addons, "Slide and overlay/session events", "Local WSS")
Rel(effects_client, macos_addons, "Press tile / fetch catalog / ping", "Local HTTP :55123")
@enduml
```

### What the daemon owns today

- [`daemon/__main__.py`](daemon/__main__.py) is a single-process orchestrator. It starts:
  - the lock and heartbeat
  - the embedded host server
  - the persistent daemon WebSocket client
  - `SlidesRunner`
  - the local addons bridge client
  - the 1-second loop that drains pending work and refreshes session state
- [`daemon/host_server.py`](daemon/host_server.py) is the actual host control plane. It mounts local feature routers first and only then falls back to a reverse proxy for remaining `/api/*` and `/ws/*` paths.
- Local feature routers are the authoritative live application surface:
  - participant identity and personalised snapshots from [`daemon/participant/router.py`](daemon/participant/router.py)
  - quiz state from [`daemon/quiz/router.py`](daemon/quiz/router.py) and [`daemon/quiz/state.py`](daemon/quiz/state.py)
  - word cloud, Q&A, code review, debate, activity switching, misc, leaderboard, slides, and session lifecycle from the matching `daemon/*/router.py` and `daemon/*/state.py` modules
  - the secret FX link from [`daemon/fx/router.py`](daemon/fx/router.py): a `host_router` under `/api/{session_id}/host/fx/*` for the footer popover's state/catalog/toggle/tile/cooldown/rotate/test controls, and a `participant_router` under `/api/participant/fx/{token}[/info|/fire]` reached anonymously through Railway's `/fx/*` relay. Two brakes are enforced here, both server-side: a master switch (`participant_state.fx_enabled`, off at the start of every session) and a monotonic-clock cooldown. A successful fire notifies the host over `daemon/ws_publish.py` with `fx_fired {tile_n, label, at}` — no token, no participant identity, by design.
- The host page loads its full snapshot from [`daemon/host_state_router.py`](daemon/host_state_router.py), which aggregates local state plus file-backed notes, key points, slide logs, and session metadata.
- Participant REST traffic forwarded by Railway lands on the same daemon routers. The daemon's write-back middleware stores semantic events in `X-Write-Back-Events`, and [`daemon/proxy_handler.py`](daemon/proxy_handler.py) converts those into daemon-WS `broadcast` or `send_to_host` messages so Railway can fan out updates.
- Persistent daemon files are managed by [`daemon/session_state.py`](daemon/session_state.py):
  - `global-state.json` for global daemon stack/session metadata
  - `session-state.json` per session folder
  - session artifacts such as `ai-summary.md`, slide manifests, uploads, and normalized transcripts
- The current summary path is file-backed. [`daemon/summary/loop.py`](daemon/summary/loop.py) primarily republishes key points from `ai-summary.md`, while legacy/fallback summary content can still exist in the session folder; it does not currently call Claude itself.
- Claude-backed paths are currently:
  - [`daemon/debate/ai_cleanup.py`](daemon/debate/ai_cleanup.py) for debate cleanup/suggestions
  - [`daemon/codereview/router.py`](daemon/codereview/router.py) for code-review smart paste
  - both go through [`daemon/llm/adapter.py`](daemon/llm/adapter.py) to [`daemon/llm/claude_cli.py`](daemon/llm/claude_cli.py) (headless `claude -p` on the trainer's subscription). Quizzes do not call an LLM: questions are pre-written and queued via [`daemon/quiz_queue/router.py`](daemon/quiz_queue/router.py).
- The daemon also performs two infrastructure jobs that are easy to miss:
  - static asset sync via [`daemon/static_sync.py`](daemon/static_sync.py), driven by Railway's `sync_files` message on daemon WS connect
  - participant upload handoff via [`daemon/upload.py`](daemon/upload.py), which downloads temp files from Railway into the current session folder and then acks Railway to delete them
- The daemon has a second, HTTP-shaped edge to the Mac apps, alongside the existing `ws://127.0.0.1:8765` bridge in [`daemon/addon_bridge_client.py`](daemon/addon_bridge_client.py). [`daemon/effects_client.py`](daemon/effects_client.py) calls `http://127.0.0.1:55123` (Victor Mac, which forwards to Victor Effects on `:55124` — the daemon never talks to that port directly) to press a soundboard tile, fetch the live tile catalog, or check whether the effects app is up. It never raises into a request handler and never lets a caller-supplied string reach those URLs as a path segment — `press_tile()` takes an `int` — because the effects ports have no authentication of their own.
- Files the trainer opens in IntelliJ are turned into GitHub links, not just logged. [`daemon/addon_bridge_client.py`](daemon/addon_bridge_client.py) hands each `git_file_opened` event `(url, branch, path)` to [`daemon/files_md.py`](daemon/files_md.py), which resolves a blob URL against the branch captured at open time (falling back to the repo's default branch) via [`daemon/github_client.py`](daemon/github_client.py), and upserts the entry by `(repo, path)` into `opened-files.md` in the session folder — the same file is both the persisted state and the markdown participants receive (HTML comments stripped) from [`daemon/misc/router.py`](daemon/misc/router.py). Because files opened during live coding are frequently not pushed yet, `python3 -m daemon.relink_open_files [--session-folder PATH]` re-resolves every link from scratch; the training summarizer runs it before writing a summary so it can cite files by URL.

---

## Frontend Surfaces

| Surface | Served from | Primary files | Runtime behavior |
| --- | --- | --- | --- |
| Participant join page | Railway | [`static/landing.html`](static/landing.html) | 6-character session code entry, retry/reconnect hints, redirect into `/{session_id}`. |
| Participant app | Railway | [`static/participant.html`](static/participant.html), [`static/participant.js`](static/participant.js) | Connects to `/ws/{session_id}/{uuid}`, fetches personalised state from `/{session_id}/api/participant/state`, and drives voting, Q&A, debate, slides, uploads, notes, key points, and emoji. |
| Host landing | Local daemon host server (same files also mounted on Railway) | [`static/host-landing.html`](static/host-landing.html), [`static/host-landing.js`](static/host-landing.js) | Creates or resumes sessions via local `/api/session/*` routes and redirects to `/host/{session_id}`. |
| Host app | Local daemon host server (same files also mounted on Railway) | [`static/host.html`](static/host.html), [`static/host.js`](static/host.js) | Connects to `/ws/{session_id}/__host__` through the daemon proxy, loads `/api/{session_id}/host/state`, and performs host-only actions against local daemon APIs. |
| Shared browser helpers | Both | [`static/utils.js`](static/utils.js), [`static/version-age.js`](static/version-age.js), [`static/version-reload.js`](static/version-reload.js) | Common REST/WS helpers, modal utilities, deploy-age rendering, and forced reload when static sync changes assets. |
| One live tab | Both (participant app + host app) | [`static/tab-lease.js`](static/tab-lease.js), [`static/inactive-tab.html`](static/inactive-tab.html) | Each page claims a lease in `<head>` over the `interact-live-tab` BroadcastChannel, keyed by (page kind, session, identity): `pax\|<session>\|<uuid>` or `host\|<session>\|`. The newest claim wins; the older tab drops its socket (no reconnect) and its floating reactions, then `window.close()`s, or, when the browser refuses (a tab the user opened), `location.replace`s itself with the inactive page, whose one button reloads the original URL and so takes over again. Another identity (another browser context: incognito, profile, Playwright context) never collides, so multi-participant testing is unaffected. |
| Reactions bar + floating reactions | Both | [`static/reactions-bar.js`](static/reactions-bar.js), [`static/reactions-bar.css`](static/reactions-bar.css), [`static/reactions-float.js`](static/reactions-float.js) | The bar's rendering, stacks, A/B/C/D ticks and send functions, shared by the participant page and the host panel (each page sets `ReactionsBar.post`: the participant posts as its uuid through Railway, the host panel as `__host__` to the loopback daemon). "Float reactions" (Document Picture-in-Picture, Chromium desktop only) moves the page's own bar element into an always-on-top window and back on `pagehide`; a panel opening announces itself on the `interact-float-panel` BroadcastChannel so another tab of the same origin and session closes its own. |
| FX page | Served dynamically by the daemon, not by Railway's static pages router | [`static/fx.html`](static/fx.html) | Reached anonymously at `https://interact.victorrentea.ro/fx/<token>`, relayed by Railway straight to [`daemon/fx/router.py`](daemon/fx/router.py)'s `GET /api/participant/fx/{token}`, which reads the file off disk and returns it as `text/html`. One button; polls `/info` and posts `/fire`. No session, no UUID, no join flow. |

### Browser behavior worth remembering

- There is still no frontend build step. The repo ships plain HTML, CSS, and large controller-style JavaScript files.
- Host and participant browser WebSockets are mostly receive-oriented; state mutations are performed over REST and then reflected back through Railway broadcast events.
- The host browser still has one outbound WebSocket fallback path in [`static/host.js`](static/host.js) for `emoji_reaction` if the REST path fails.

---

## State and Persistence

| Layer | Current owner | Where it lives | Notes |
| --- | --- | --- | --- |
| Railway runtime bridge state | [`railway/shared/state.py`](railway/shared/state.py) | In memory inside the Railway process | Tracks connected participants/host/daemon, session id/name, slide cache status, temp uploads, and a few mirrored UI fields. Lost on Railway restart. |
| Railway temp files | Railway | `.server-data/uploads`, `/tmp/slides-cache` | Temporary participant uploads and cached Google Drive PDFs. |
| Startup-generated static metadata | Railway and local daemon host server | `static/version.js`, `static/deploy-info.json` | Stamped at startup; `version.js` is excluded from static sync. |
| Daemon live feature state | `daemon/*/state.py` modules | In memory inside the daemon process | `participant_state`, `quiz_state`, `wordcloud_state`, `qa_state`, `codereview_state`, `debate_state`, `misc_state`, `leaderboard_state`, and session stack helpers. |
| Daemon persisted session state | [`daemon/session_state.py`](daemon/session_state.py) | Session folders under `SESSIONS_FOLDER` | `global-state.json`, `session-state.json`, session metadata, uploads, key points, slide manifests. |
| Transcript inputs | Host filesystem | Normalized `YYYY-MM-DD transcription.txt` files under `TRANSCRIPTION_FOLDER` | Current consumers read normalized files only; raw transcript normalization is not implemented in this repo anymore. |
| Summary inputs | Host filesystem | `ai-summary.md` in the session folder | Summary publication reads `ai-summary.md`. |
| Opened files | [`daemon/files_md.py`](daemon/files_md.py) | `opened-files.md` in the session folder | GitHub blob links per `(repo, path)`, keyed to the branch captured at open time (falling back to the repo default branch). Same file is the persisted state and the sanitized wire format served to participants; re-resolved wholesale by `python3 -m daemon.relink_open_files`. |
| Local materials index | [`daemon/rag/indexer.py`](daemon/rag/indexer.py), [`daemon/rag/retriever.py`](daemon/rag/retriever.py) | `~/.workshop-rag/chroma` | Local ChromaDB index, built in the background; retriever helpers exist but nothing queries it today. |

---

## Key Runtime Flows

1. Host session start or resume
   - The host opens `http://127.0.0.1:1234/host`.
   - [`static/host-landing.js`](static/host-landing.js) calls local `/api/session/create` or `/api/session/resume`.
   - [`daemon/session/router.py`](daemon/session/router.py) queues a `session_request`; the main loop creates or restores the session folder and persists session metadata.
   - [`daemon/session_state.py`](daemon/session_state.py) sends `set_session_id` over `/ws/daemon`, and Railway starts accepting the new `/{session_id}` participant route.

2. Participant state load and command round-trip
   - The participant page on Railway opens `/ws/{session_id}/{uuid}` and fetches `/{session_id}/api/participant/state`.
   - Railway forwards `/{session_id}/api/participant/*` to the daemon through [`railway/features/ws/proxy_bridge.py`](railway/features/ws/proxy_bridge.py).
   - [`daemon/proxy_handler.py`](daemon/proxy_handler.py) calls the local daemon FastAPI route and forwards write-back events back through the daemon WebSocket.
   - Railway fans those events out to connected participant and host browsers.

3. Host action
   - The host page calls local `/api/{session_id}/...` endpoints on the daemon host server.
   - Local daemon routers mutate the authoritative feature state singletons.
   - [`daemon/ws_publish.py`](daemon/ws_publish.py) emits typed `broadcast` or `send_to_host` messages through the daemon WebSocket.
   - Railway mirrors the resulting events to participant browsers and the proxied host WebSocket.

4. Slide cache fill and participant download
   - [`daemon/slides/loop.py`](daemon/slides/loop.py) loads the catalog into `misc_state`; participants list it through `/{session_id}/api/slides`.
   - On cache miss, `/{session_id}/api/slides/check/{slug}` reaches the daemon, which sends a `download_pdf` message to Railway with the Google Drive export URL.
   - Railway downloads the PDF into `/tmp/slides-cache`, broadcasts `slides_cache_status`, and then serves `/{session_id}/api/slides/download/{slug}`.
   - Current slide changes arrive from [`daemon/addon_bridge_client.py`](daemon/addon_bridge_client.py) and are broadcast as `slides_current`.

5. Participant upload handoff
   - The participant posts a file to `/{session_id}/api/upload` on Railway.
   - Railway streams the upload into `.server-data/uploads`, stores metadata in `AppState`, and sends `file_ready_for_download` to the daemon.
   - [`daemon/upload.py`](daemon/upload.py) downloads the file into the current session folder, notifies the host UI, and then calls Railway's ack endpoint so Railway can delete the temp file.

6. Static asset sync
   - On daemon WebSocket connect, Railway sends `sync_files` with hashes of its current `static/` tree.
   - [`daemon/static_sync.py`](daemon/static_sync.py) diffs local `static/` content and calls `/internal/upload-static` or `/internal/delete-static` as needed.
   - If files changed, the daemon broadcasts a `reload` event so open browsers refresh against the new synced assets.

7. Session materials zip (Google Drive firewall fallback)
   - Some clients block `drive.google.com`, which makes the participant sidebar's Google Drive entry useless for them. The download glyph next to it serves the same content through the Railway relay instead.
   - The participant calls `GET /{session_id}/api/materials/zip`. If [`railway/features/materials/router.py`](railway/features/materials/router.py) holds an archive younger than 60s it serves it straight from `.server-data/materials`.
   - Otherwise Railway pushes `build_materials_zip` over the daemon WebSocket and awaits a Future. Concurrent clicks share that one Future — the same dedup shape as `_pending_refresh` in the slides router — so a cohort of 25 costs one build, not 25.
   - [`daemon/materials/zip_builder.py`](daemon/materials/zip_builder.py) zips the local session folder (already on disk via the DriveFS mirror, so Google is never in the path), excluding `session-state.json`, `attendees.md`, and junk, and guarding at 25 MB. [`daemon/materials/upload.py`](daemon/materials/upload.py) POSTs it to `/api/materials/zip/upload` with host Basic auth — or posts an `error` field so waiting participants fail fast instead of sitting out the 20s timeout.
   - The upload also names the session's slide decks: [`daemon/materials/viewed_decks.py`](daemon/materials/viewed_decks.py) picks every deck with at least 2 minutes of airtime, most-viewed first. Railway adds each one's PDF from its own slides cache (`/tmp/slides-cache`) as `slides/<Title>.pdf`, up to 100 MB in all, so no deck crosses the trainer's uplink; a deck not cached yet is left out and fetched from Google Drive in the background for the next build. An invalid deck entry is dropped, never the archive.
   - Every failure path prefers a stale archive over an error, because a participant clicking this button usually has no working alternative; `503` only when nothing was ever built.
   - This is deliberately **not** the `MaterialsMirrorRunner` removed in `dc1228ea`: no background tick, no per-file endpoints, and `materials/` is never mirrored.

8. Session wiki (Obsidian vault → Quartz site)
   - The training-summarizer skill writes an Obsidian vault into `<session folder>/wiki/` (entry page `Home.md`). [`daemon/wiki/publisher.py`](daemon/wiki/publisher.py), ticked from the main loop, stats its pages at most every 5s and builds only once the vault changed **and** has been untouched for 20s (the summarizer writes in bursts).
   - [`daemon/wiki/builder.py`](daemon/wiki/builder.py) runs [Quartz](https://quartz.jzhao.xyz) (open source; installed once by `scripts/setup-quartz.sh` into `~/.cache/training-assistant/quartz`) with the config/layout/CSS in `daemon/wiki/quartz/` plus `patch-graph.py` (Obsidian-look graph). `nice`d, in a background thread, on a temp copy of this session's vault only. `Home.html` is copied over the site root.
   - The site is zipped and POSTed to `/api/wiki/upload` (host Basic auth). [`railway/features/wiki/router.py`](railway/features/wiki/router.py) unpacks it (zip-slip guarded) into `.server-data/wiki/<session_id>/`, **deleting every other session's site**, and serves it as static files at `/{session_id}/wiki/*` (the link to share; old `/wiki-site/*` links redirect, and the participant page's Wiki tab is `/{session_id}/wiki-tab`) behind `require_active_session` — page views never reach the daemon, and a past cohort's link 404s.
   - **Theme**: `daemon/wiki/quartz/darkmode.inline.ts` replaces Quartz's own script and reads the participant page's `interact-theme` key (`static/theme.js`), so the picker in the sidebar drives the wiki too, live, through the `storage` event.
   - A typed `wiki_updated` broadcast (and `wiki_updated_at` in `/state`) shows the participant's **Wiki** menu entry, an iframe onto the site. On a Railway reconnect the daemon re-sends the cached zip instead of rebuilding.
   - **Follow the trainer's note**: on the host machine (`ON_HOST_MACHINE` cookie) the wiki's `note-pane.ts` POSTs the note it opens or closes to the daemon's loopback `POST /wiki/note` — from the participant page's Wiki tab and from the wiki opened in a tab of its own alike (CORS + Private-Network-Access preflight let the Railway origin reach `127.0.0.1:1234`). The daemon keeps the slug (`wiki_note` in `/state`, in memory, cleared on a new session) and broadcasts a typed `wiki_note`. Each participant page with **Follow** ticked postMessages it into the wiki iframe, which opens that note's popover by its dot (`PaneGraph.position`, centred when the dot is hidden or off screen); opening another note by hand unticks Follow for that page load.
   - **Talk notes**: the trainer's VS Code (victor-vsc `talk-notes.js`) POSTs the notes file it has open to the daemon's loopback `POST /notes/live` — cursor, selection, folded headers, the text only when it changed, and `focused` when that window is in front. The daemon accepts only the active session's notes file (`daemon/misc/talk_notes.py`), keeps it in memory (`talk_notes` in `/state`) and, in talk mode, broadcasts `talk_notes`; `presenter_view` (`slides` | `notes`) flips to notes on a focused report and back to slides on a new slide or when PowerPoint comes to the front (addons `slide_presenting_now.frontmost`). `talk.html` renders it with `static/talk-notes.js` and follows both.

9. Participant engagement tracking
   - The participant page's `Engagement` module accumulates per-view active time / visits / clicks (active = tab visible plus an interaction within 60s) and flushes deltas to `POST /{session_id}/api/participant/activity` (≤ every 30s while active, plus on tab hide/unload) with the `X-Participant-ID` header; Railway proxies these through [`daemon/proxy_handler.py`](daemon/proxy_handler.py) like other `/api/participant/*` calls.
   - [`daemon/participant/router.py`](daemon/participant/router.py) merges the deltas into `ParticipantState.engagement` (uuid -> view -> time/visits/clicks) and stamps ephemeral `last_active_at` / `last_view`, then notifies the host via the existing `_notify_host_participant_list()` (no new WS message type).
   - The 3-second snapshot loop in [`daemon/__main__.py`](daemon/__main__.py) persists cumulative engagement into `PersistedParticipant.engagement` in `session-state.json`; `ParticipantState.sync_from_restore` restores it on session reopen.
   - `_build_host_participants_list` adds `engagement`, `last_active_at`, and `last_view` to each participant dict, riding to the host on the existing `participant_list_updated` message and the `/host/state` load.
   - The host browser derives "active now" locally from `last_active_at` (a 2s ticker counts participants seen within ~75s, so the count decays on its own) and renders the `👁 N active` footer badge with a hover popover showing the cumulative per-view time/visits/clicks breakdown.

---

## Sequence Diagrams

### Session Lifecycle and Recovery

This diagram covers the daemon-first session start, folder resume, disk restore, and Railway reconnect path for the active `session_id`.

Current code path / behavior family: [`daemon/session/router.py`](daemon/session/router.py), [`daemon/session/state.py`](daemon/session/state.py), [`daemon/__main__.py`](daemon/__main__.py), [`daemon/session_state.py`](daemon/session_state.py), [`railway/features/ws/router.py`](railway/features/ws/router.py)

![session lifecycle and recovery](docs/sequences/manual/svg/01-session-lifecycle-and-recovery.svg)

### Participant Join and Geolocation

This diagram covers UUID-based participant registration, session-scoped state bootstrap, presence updates, and optional location sharing back to the host view.

Current code path / behavior family: [`static/participant.js`](static/participant.js), [`daemon/participant/router.py`](daemon/participant/router.py), [`daemon/participant/state.py`](daemon/participant/state.py), [`railway/features/ws/proxy_bridge.py`](railway/features/ws/proxy_bridge.py), [`railway/features/ws/router.py`](railway/features/ws/router.py)

![participant join and geolocation](docs/sequences/manual/svg/02-participant-join-and-geolocation.svg)

### Quiz

This diagram covers queuing pre-written quiz questions plus the live quiz lifecycle: the host fires a question, participants vote, the host ends the quiz and reveals the correct answers.

Current code path / behavior family: [`daemon/quiz_queue/router.py`](daemon/quiz_queue/router.py), [`daemon/quiz_queue/queue.py`](daemon/quiz_queue/queue.py), [`daemon/quiz/router.py`](daemon/quiz/router.py), [`daemon/quiz/state.py`](daemon/quiz/state.py)

![quiz](docs/sequences/manual/svg/03-quiz.svg)

### Q&A and Word Cloud

This diagram covers participant word submissions, anonymous question and upvote flows, host moderation, and the score updates emitted alongside those actions.

Current code path / behavior family: [`daemon/wordcloud/router.py`](daemon/wordcloud/router.py), [`daemon/wordcloud/state.py`](daemon/wordcloud/state.py), [`daemon/qa/router.py`](daemon/qa/router.py), [`daemon/qa/state.py`](daemon/qa/state.py), [`daemon/ws_publish.py`](daemon/ws_publish.py)

![q&a and word cloud](docs/sequences/manual/svg/04-qa-and-wordcloud.svg)

### Code Review and Debate

This diagram covers host-launched code review and debate activities, participant submissions, scoring, and the Claude cleanup step that now only applies to debate arguments.

Current code path / behavior family: [`daemon/codereview/router.py`](daemon/codereview/router.py), [`daemon/codereview/state.py`](daemon/codereview/state.py), [`daemon/debate/router.py`](daemon/debate/router.py), [`daemon/debate/state.py`](daemon/debate/state.py), [`daemon/debate/ai_cleanup.py`](daemon/debate/ai_cleanup.py)

![code review and debate](docs/sequences/manual/svg/05-code-review-and-debate.svg)

### Slides Cache and Follow Trainer

This diagram covers slide catalog loading, Railway PDF cache fill and refresh, and the live follow-trainer flow driven by PowerPoint events from the local addons bridge.

Current code path / behavior family: [`daemon/slides/loop.py`](daemon/slides/loop.py), [`daemon/slides/router.py`](daemon/slides/router.py), [`daemon/addon_bridge_client.py`](daemon/addon_bridge_client.py), [`railway/features/slides/router.py`](railway/features/slides/router.py), [`railway/features/slides/cache.py`](railway/features/slides/cache.py)

![slides cache and follow trainer](docs/sequences/manual/svg/06-slides.svg)

### Participant-to-Host Inputs and Emoji

This diagram covers participant paste and feedback actions, Railway-to-daemon upload handoff, and best-effort emoji delivery to both the host UI and desktop overlay.

Current code path / behavior family: [`daemon/misc/router.py`](daemon/misc/router.py), [`daemon/misc/state.py`](daemon/misc/state.py), [`daemon/emoji/router.py`](daemon/emoji/router.py), [`daemon/upload.py`](daemon/upload.py), [`railway/features/upload/router.py`](railway/features/upload/router.py)

![participant-to-host inputs and emoji](docs/sequences/manual/svg/07-participant-to-host-inputs-and-emoji.svg)

### Activity, Summary, and Leaderboard

This diagram covers activity switching, file-backed notes and summary publication, participant state refreshes, and host-controlled leaderboard reveal and hide.

Current code path / behavior family: [`daemon/activity/router.py`](daemon/activity/router.py), [`daemon/participant/router.py`](daemon/participant/router.py), [`daemon/misc/router.py`](daemon/misc/router.py), [`daemon/summary/loop.py`](daemon/summary/loop.py), [`daemon/leaderboard/router.py`](daemon/leaderboard/router.py)

![activity, summary, and leaderboard](docs/sequences/manual/svg/08-activity-summary-and-leaderboard.svg)

---

## Practical Implications

- If a live feature changes participant or host behavior, the code probably belongs in `daemon/` first, not `railway/`.
- If a change affects participant page bootstrapping, session validation, slide downloads, temporary uploads, or browser/daemon WebSocket transport, it probably belongs in `railway/`.
- If a host bug reproduces only through `http://127.0.0.1:1234/host`, inspect [`daemon/host_server.py`](daemon/host_server.py), the local routers it mounts, and the `proxy_handler` / `ws_publish` bridge before touching Railway.
- If participant behavior and host behavior disagree, check whether the issue is in:
  - the daemon-owned source of truth (`daemon/*/state.py`, `host_state_router.py`, `participant/router.py`)
  - the Railway fan-out layer (`railway/features/ws/*`)
  - a stale static asset that was not synced yet
