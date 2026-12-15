# Product requirements

Aura is a voice-first personal conversational companion first and an assistant second. It is
lightweight: a small conversational harness, not an agent framework.

## Goals
- Natural, low-latency spoken conversation, using native full-duplex speech (Haru) where the
  provider supports it, and an interruptible cascaded STT → LLM → TTS pipeline otherwise.
- User-chosen inference providers (OpenAI-compatible first, Haru second).
- Efficient, correctable, deletable personal memory (Aura Lite Memory; optional native Memorilla).
- Hands-free activation **where the OS permits**: on iOS through Siri / App Shortcuts / Action
  button (App Intents), on Android through a local wake word in a user-started foreground service.
  No continuous standby microphone on iOS.
- Mobile-first shared UI in thin native shells: **iOS primary**, Android secondary, PWA for browsers.
  Milestones are distributed to the owner's iPhone through TestFlight (Xcode install as fallback).
- Minimal configuration: provider, endpoint, API key, model, voice, personality, wake word, memory on/off.
- Simple, permission-controlled tool calling and remote internet retrieval (M1B; owner scope decision
  2026-12-15): a bounded single-loop router with native confirmation for consequential actions, no
  autonomous execution and no arbitrary commands. All external content is untrusted.
- Personalization from explicit preferences and instructions the user can view, correct and delete
  (M1B); advanced memory stays M4.

## Non-goals
Multi-agent orchestration, workflow builders, dashboards, agent trees, microservices, message brokers,
heavyweight agent frameworks, unrestricted autonomous tool execution.

## Screens
Conversation · History · Memory · Settings. Light and dark modes. Accessible controls.
Unimplemented features must be visibly marked as unavailable.

## Privacy defaults
Raw audio storage off. Standby audio never leaves the device. Microphone can be disabled instantly.
Wake words and Siri phrases are not authentication. Server access requires TLS and a device token
before any credential or conversation content is sent (ADR-0007).

Requirement IDs and status: [REQUIREMENTS-TRACEABILITY.md](REQUIREMENTS-TRACEABILITY.md).
