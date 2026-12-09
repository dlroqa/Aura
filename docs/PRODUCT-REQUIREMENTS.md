# Product requirements

Aura is a voice-first personal conversational companion first and an assistant second. It is
lightweight: a small conversational harness, not an agent framework.

## Goals
- Natural, low-latency spoken conversation, using native full-duplex speech (Haru) where the
  provider supports it, and an interruptible cascaded STT → LLM → TTS pipeline otherwise.
- User-chosen inference providers (OpenAI-compatible first, Haru second).
- Efficient, correctable, deletable personal memory (Aura Lite Memory; optional native Memorilla).
- Local wake word and screen-off / locked-screen operation **where the OS permits** (Android first).
- Mobile-first PWA plus a thin native Android shell (iOS later).
- Minimal configuration: provider, endpoint, API key, model, voice, personality, wake word, memory on/off.

## Non-goals
Multi-agent orchestration, workflow builders, dashboards, agent trees, microservices, message brokers.

## Screens
Conversation · History · Memory · Settings. Light and dark modes. Accessible controls.
Unimplemented features must be visibly marked as unavailable.

## Privacy defaults
Raw audio storage off. Standby audio never leaves the device. Microphone can be disabled instantly.
Wake words are not authentication.

Requirement IDs and status: [REQUIREMENTS-TRACEABILITY.md](REQUIREMENTS-TRACEABILITY.md).
