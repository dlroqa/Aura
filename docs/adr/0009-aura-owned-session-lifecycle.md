# ADR-0009: Siri activates Aura; Aura owns the active conversation lifecycle, including voice termination

Status: **PROPOSED** (owner direction 2026-12-09, for future milestones). Nothing is implemented.
No termination mechanism is selected. Not part of M0.1 scope. Trigger: KI-022 (see
[m0.1-ki022-termination.md](../validation/m0.1-ki022-termination.md)).

## Context

On the owner's iPhone (2026-12-09, `705d875`), "Hey Siri, stop talking to Aura" did not end an
active session because Siri did not respond while Aura's `.playAndRecord`/`.voiceChat`
voice-processing session was running (MEASURED RESULT, owner-reported). Every non-Siri path worked.
Whether iOS suppresses the voice trigger during such a session is an ENGINEERING HYPOTHESIS. It is
consistent with developer-forum reports, and no Apple documentation states it.

That audio configuration (voice processing, echo cancellation, `.voiceChat`) is what Aura's
full-duplex conversation goal needs (M2/M3). So reactivating Siri in the middle of a session is not
a dependable way to end a conversation.

## Direction (PROPOSED)

1. **Siri is primarily Aura's system-level activation mechanism** ("Talk to Aura", Shortcuts,
   Action button, lock-screen check; ADR-0005, ADR-0008). Siri stop intents stay available for when
   Siri is reachable. They are not the primary in-session stop.
2. **Once a session is active, Aura manages its own conversation lifecycle**, including natural
   voice-based termination, through the single `AuraSessionController` (one lifecycle for all
   surfaces, ADR-0005 §2).
3. **Termination must not require reactivating Siri** during an active Aura audio session.
4. **Termination must work when the remote inference provider is unavailable.** The detection that
   can end a session therefore runs on the device. A remote signal may add to it but cannot be the
   only path.
5. **Preserved paths:** in-app End/stop button, Live Activity End button, Live Activity dismissal,
   automatic time limit, Shortcuts/Action-button "Stop Aura". New mechanisms add to these and do
   not replace them.
6. **Audio configuration is not changed speculatively** to restore Siri: category, `.voiceChat`,
   echo cancellation and microphone settings stay unless evidence and a separate ADR justify a
   change.
7. Privacy rules are unchanged: detection only runs inside a user-started session (no standby
   listening), audio stays on the device for this purpose, and no raw audio is stored.

## Candidates (none selected — evidence required first)

| Candidate | VERIFIED (Apple docs, 2026-12-09) | UNVERIFIED — must be measured before selection |
| --- | --- | --- |
| **A. Local speech-command detection** with `SpeechAnalyzer` + `SpeechTranscriber` or `DictationTranscriber` (iOS 26.0+, matches Aura's deployment target) | iOS 26.0+. Apple: "`SpeechAnalyzer` transcriber modules don't send audio data of the user's voice to Apple's servers." Models are system-managed assets that are **downloaded** from Apple (`AssetInventory`), shared between apps and may be preinstalled. `SpeechTranscriber.isAvailable` / `supportedLocales` show device support; `DictationTranscriber` is the fallback for older devices. Accepts `AVAudioPCMBuffer` input (`AnalyzerInputConverter`), so it could be fed from the existing engine tap. Recognition bias: `AnalysisContext.contextualStrings` | Works on the echo-cancelled voice-processing tap without changing the session; latency to a stop decision; false-stop and missed-stop rates (including Aura's own TTS, background speech, accents); battery/thermal over long sessions; behaviour while locked or in the background; whether speech-recognition authorisation is needed (Apple's permission article says its process applies to `SFSpeechRecognizer`); offline first use if assets are not installed |
| A′. Same with `SFSpeechRecognizer` + `requiresOnDeviceRecognition` | Honoured only if `supportsOnDeviceRecognition` is true. Otherwise it is a network service. Apple documents per-device/per-app limits and plans for a **one-minute audio limit**. Requires `NSSpeechRecognitionUsageDescription` and authorisation | Whether the documented limits apply on-device. Likely unsuited to long sessions (one-minute limit) → lower priority than A |
| **B. Verified conversational termination intent** (the conversation model or a dialogue policy decides the user means to end, for example "that's all, thanks") | — (no Aura conversation exists yet; M1/M2) | Precision and recall on a labelled set; needs the remote provider, so **cannot satisfy rule 4 alone**. At most a second path alongside A or the manual paths |

A spike to gather this evidence needs owner authorisation and a milestone assignment. The earliest
useful point is M2 (the first milestone with a streaming voice conversation). Required evidence
before selection: an on-device measurement on the owner's iPhone covering items in the UNVERIFIED
column, recorded as MEASURED RESULT, plus a privacy review.

## Alternatives not taken

- Changing `.voiceChat` or disabling voice processing to bring back "Hey Siri" (rejected by the
  owner: it trades away full-duplex quality, and there is no evidence that it helps).
- Relying only on Siri stop intents for hands-free termination (shown unreliable during a session).
- Remote-model-only termination (fails when the provider is unreachable).

## Consequences

- Until this ADR is implemented, Aura has **no hands-free voice stop during an active session** on
  iOS. Termination relies on the preserved non-voice paths (KI-022 proposal).
- ROADMAP and traceability carry this as PROPOSED requirement AURA-SESSION-001. It needs owner
  approval to be scheduled.
