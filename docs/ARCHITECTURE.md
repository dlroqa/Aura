# Architecture

Modular monolith with interchangeable inference and memory adapters (ADR-0001).

```
 Shared React UI (PWA) ─────┐                      ┌─> Inference adapters (OpenAI-compatible, Haru, …)   [M1, M3]
 iOS shell (Capacitor,      │  HTTPS (ADR-0007)    │
   primary) + Swift session ├───────────────────> Conversational harness (FastAPI)                     [M1+]
 Android shell (Capacitor,  │                      │
   secondary) + Kotlin audio┘                      └─> Memory adapter (Lite: SQLite+FTS5; opt. Memorilla) [M4, M7]

 iOS activation surfaces ──> AuraSessionController (one lifecycle) ──> NativeAudioSessionDriver
   mic button · Siri App Intent · App Shortcut · Action button · probe      (AVAudioSession + AVAudioEngine)
```

## Boundaries (binding)
- Provider-specific behaviour lives only inside its adapter; the harness negotiates declared capabilities.
- Memory is independent of the inference provider; retrieval never blocks per-audio-frame processing.
- The frontend does not know provider internals; it consumes the harness API and `features` flags.
- Native audio never depends on the WebView: iOS uses the Swift `AuraSessionController`; Android
  background audio (M6) runs in a native foreground service.
- iOS: every activation surface goes through `AuraSessionController` (idempotent start/stop,
  bounded sessions). Siri only activates Aura; it never provides audio or context (ADR-0005).

## What exists at M0 (VERIFIED by tests)
| Component | Path | Notes |
| --- | --- | --- |
| Server app factory | `server/aura_server/app.py` | `GET /api/health` → `{status, service, version, api_version, features}`; all `features` false. CORS allow-list (GET only, no credentials). OpenAPI/docs disabled. Optionally serves the built web client at `/`. |
| Config | `server/aura_server/config.py` | Env only: `AURA_ALLOWED_ORIGINS`, `AURA_WEB_DIST`, `AURA_HOST` (default 127.0.0.1), `AURA_PORT` (8000). |
| Web shell | `apps/web/src` | Hash routes `#/conversation|history|memory|settings`, theme (system/light/dark, persisted), backend URL setting + health check, mic probe. |
| PWA | `apps/web/vite.config.ts` | vite-plugin-pwa `generateSW`; SW registered only outside the native shell. |
| Android (secondary) | `apps/mobile/android` | Capacitor 9 project; `MainActivity.kt`, `AuraAudioProbePlugin.kt`, `AudioLevels.kt`. |
| iOS (primary, M0.1) | `apps/mobile/ios` | Capacitor 9 SPM project, iOS 26.0+. `Aura/Session` (controller, types), `Aura/Audio` (AVAudioSession/AVAudioEngine driver, level stats, activation tone), `Aura/Intents` (Start/Stop intents, App Shortcuts), `Aura/Bridge` (`AuraSession` plugin). Web side: `lib/nativeSession.ts`, `screens/NativeConversation.tsx` (rendered only in the iOS shell). |
| Device auth (M0.1, ADR-0007 part) | `server/aura_server/auth.py`, `tokens.py` | Bearer-token ASGI middleware on `/api/*` (health public), hashed token file, token CLI, `GET /api/session`; access-log query redaction. Client: `lib/backend.ts` `credentialsAllowed`. |
| iOS lock-screen experiment (M0.1, ADR-0008) | `Aura/Intents/LockScreenCheckIntent.swift`, `Aura/LiveActivity/`, `AuraLiveActivity/` (widget extension) | AudioRecordingIntent + Live Activity; `LiveActivitySessionCoordinator` couples one Live Activity to the single `AuraSessionController` session (no second audio path). |
| Container | `Dockerfile`, `docker-compose.yml` | Node build stage → Python 3.14 slim runtime, non-root uid 10001, read-only FS OK. |

## M1A–M1B harness (PROPOSED, ADR-0011…0017 revision 2; direction approved, final approval pending; nothing implemented)
Per-component placement inside this modular monolith (ADR-0015):
- **Backend packages** (no new service, no agent framework): `harness/` (conversation, context
  assembly, orchestration), `inference/` (adapters; fake in M1A, first real provider last in M1B),
  `memory/` (`MemoryProvider`), personalization (M1B), `storage/` (authoritative SQLite warm tier,
  hot caps, `ArchiveStore`), `tools/` (registry, validation, authorisation, routing), `internet/`
  (M1B gateway), access control (ADR-0010 + ADR-0014 proofs).
- **iPhone (native):** Secure Enclave proof keys and signing, streaming client and bridge, native
  confirmations, native tool executor, protected read-only cache (M1B), optional CloudKit bridge (M1B).
  The WebView is display-only.
- **Browser/PWA:** `general` routes only in M1 (no sensitive history).
- **Storage tiers:** hot (bounded memory) / warm (server SQLite authority + read-only iPhone cache) /
  cold (optional phone-bridged CloudKit records; never a synced database file).
Specification: `milestones/M1.md`; design record: `proposals/m1-harness-architecture.md`.

## Conversation state machine (PROPOSED DESIGN, M1+)
Standby → Connecting → Listening ⇄ Responding (cascaded) or Duplex (native) → Standby;
any → Reconnecting → previous; any → Error; Standby ⇄ Sleeping. To be specified and validated in M1.

## Transport
Client ↔ server, M1: Server-Sent Events over the existing HTTPS origin (ADR-0012, PROPOSED); the
`/api` WebSocket refusal stays. WebSocket remains a candidate for M2 voice (decided in M2).
Haru also offers WebRTC; adopt only if measurements justify it. On iOS the device-side audio
transport is the native `AVAudioSession`/`AVAudioEngine` session, not WebView audio.
