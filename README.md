# Aura

A lightweight, voice-first personal conversational companion.

> **Status: M0 — installable foundation (v0.0.1).** The app shell, backend health check, PWA,
> Android packaging and a microphone feasibility probe exist. **Conversation, voice, memory and
> wake word are not implemented yet.** See [docs/PROJECT-STATE.md](docs/PROJECT-STATE.md).

| Part | Path | Stack |
| --- | --- | --- |
| Web client / PWA | `apps/web` | React 19, TypeScript 6, Vite 8, vite-plugin-pwa |
| Android shell | `apps/mobile/android` | Capacitor 9, Kotlin (AGP 9.4 built-in Kotlin) |
| Backend | `server/aura_server` | Python 3.14, FastAPI, uvicorn |
| Tests | `tests/` | pytest, Vitest, Playwright + axe |
| CI | `.github/workflows/ci.yml` | GitHub Actions |

## Quick start

```bash
# Backend + built web client in one container (http://127.0.0.1:8000)
docker compose up --build

# Or for development
npm ci && uv sync --frozen
uv run python -m aura_server &          # API on 127.0.0.1:8000
npm run dev -w apps/web                 # UI on http://localhost:5173 (proxies /api)
```

Android: download the `aura-android-debug-apk-<sha>` artifact from a green CI run and follow
[docs/DEVICE-TESTING.md](docs/DEVICE-TESTING.md).

## Documentation
Start with [AGENTS.md](AGENTS.md), then [docs/PROJECT-STATE.md](docs/PROJECT-STATE.md).
Architecture: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Roadmap: [docs/ROADMAP.md](docs/ROADMAP.md).

## License
Not yet chosen by the project owner (see [docs/KNOWN-ISSUES.md](docs/KNOWN-ISSUES.md)).
