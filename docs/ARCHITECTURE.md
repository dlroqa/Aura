# Architecture

Modular monolith with interchangeable inference and memory adapters (ADR-0001).

```
 Web client (React PWA) ──┐                       ┌─> Inference adapters (OpenAI-compatible, Haru, …)   [M1, M3]
 Android shell (Capacitor │  HTTPS / WebSocket    │
   + native Kotlin audio) ├────────────────────> Conversational harness (FastAPI)                     [M1+]
                          │                       │
 Native audio engine ─────┘ (M5/M6: FGS, wake)    └─> Memory adapter (Lite: SQLite+FTS5; opt. Memorilla) [M4, M7]
                                                         └─> SQLite
```

## Boundaries (binding)
- Provider-specific behaviour lives only inside its adapter; the harness negotiates declared capabilities.
- Memory is independent of the inference provider; retrieval never blocks per-audio-frame processing.
- The frontend does not know provider internals; it consumes the harness API and `features` flags.
- Background audio (M6) runs in a native Android foreground service and must not depend on the WebView.

## What exists at M0 (VERIFIED by tests)
| Component | Path | Notes |
| --- | --- | --- |
| Server app factory | `server/aura_server/app.py` | `GET /api/health` → `{status, service, version, api_version, features}`; all `features` false. CORS allow-list (GET only, no credentials). OpenAPI/docs disabled. Optionally serves the built web client at `/`. |
| Config | `server/aura_server/config.py` | Env only: `AURA_ALLOWED_ORIGINS`, `AURA_WEB_DIST`, `AURA_HOST` (default 127.0.0.1), `AURA_PORT` (8000). |
| Web shell | `apps/web/src` | Hash routes `#/conversation|history|memory|settings`, theme (system/light/dark, persisted), backend URL setting + health check, mic probe. |
| PWA | `apps/web/vite.config.ts` | vite-plugin-pwa `generateSW`; SW registered only outside the native shell. |
| Android | `apps/mobile/android` | Capacitor 9 project; `MainActivity.kt`, `AuraAudioProbePlugin.kt`, `AudioLevels.kt`. |
| Container | `Dockerfile`, `docker-compose.yml` | Node build stage → Python 3.14 slim runtime, non-root uid 10001, read-only FS OK. |

## Conversation state machine (PROPOSED DESIGN, M1+)
Standby → Connecting → Listening ⇄ Responding (cascaded) or Duplex (native) → Standby;
any → Reconnecting → previous; any → Error; Standby ⇄ Sleeping. To be specified and validated in M1.

## Transport
WebSocket is the initial candidate (ADR to be written in M1). Haru also offers WebRTC; adopt only
if measurements justify it.
