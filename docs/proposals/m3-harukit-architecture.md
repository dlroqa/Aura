# Aura — Owner-approved M3 architectural directive

Date: 2026-12-15
Status: Approved planning direction; implementation deferred; technical acceptance pending.

## Sequencing and preservation
Do not interrupt M1A–M1B, modify active branches, cancel CI, change entitlements or start voice implementation early. M1A acceptance precedes M1B; M2 establishes streaming voice and replaceable speech interfaces; M3 evaluates native Haru. M4–M8 remain unchanged, including optional M7 Memorilla. At the next authorized documentation checkpoint, reconcile this directive into docs/ROADMAP.md, an additive or superseding ADR, and the M3 specification. Review existing implementation before changing anything.

## Mandatory upstream evaluation
- https://github.com/yanyantukebo1224/haru-4b-iphone (reviewed tree 5ec15e60141a0fdf6f74b5c12fea7150b7a56550)
- https://github.com/higurashi-ai/Haru
- Audit and pin upstream revisions; review Apache 2.0 notices and separate model, voice and dependency licenses.
- Evaluate reuse of HaruBackbone.swift (MLX/Metal inference), HaruWeights.swift (quantized weights), HaruCodec.swift, HaruAudio.swift, HaruPlayback.swift, HaruTurnTaking.swift, HaruConversation.swift, HaruEngine.swift, HaruModelInstaller.swift, HaruSession.swift and Tools/prepare.py. Avoid importing sample UI or unnecessary experimental speech.cpp binary. Reproduce the upstream native iPhone baseline first.

## Aura Haru Lite and Adaptive Vocabulary Optimization (AVO)
- Native MLX Swift/Metal preferred; no mandatory remote GPU. Preserve backend modular monolith, authoritative conversation orchestration, memory, personalization, internet and tool routing. Keep native security and Aura-owned session termination.
- Verify whether Haru can expose reliable transcripts and faithfully speak separate backend model output. Do not assume autonomous speech-to-speech is independent STT/TTS. Retain M2 cascaded fallback; autonomous mode or remote GPU fallback requires separate approval.
- Benchmark full-vocabulary 8-, 6-, 5- and 4-bit configurations before pruning; tune mixed precision for sensitive layers and codecs. Upstream converter supports these backbone precisions; not proof of device performance.
- Generalize upstream Japanese pruning of shared embedding/output matrix and token ID remapping to English-first and optional multilingual profiles. Use representative corpora; retain byte fallbacks, control IDs, prompt coverage, names, numbers, technical terms and code-switching capability. Validate tokenization/remapping and speech quality; retain full-vocabulary fallback. Explore shared compatible backbone with separate embedding packs; no unsafe mid-session switching.
- Preconvert off-device; optional versioned integrity-verified downloads, free-space checks, atomic install, protected storage, no default cloud backup of downloadable weights, user deletion, unload on session end and thermal-aware operation.
- Upstream reports 5.5 GB installed MLX and 10.5 GB initial transfer. Aim for 3–4 GB installed Lite; under 3 GB is a stretch goal, not a promise. Measure actual download, installation and temporary disk space separately from RAM.

## Acceptance gates
GitHub Actions first: pinned dependency/provenance and license review, converter and manifest tests, token coverage/remapping tests, builds, security and regressions, unsigned archive and ATS verification. Avoid multi-GB weights in routine CI. Check Swift/Xcode/iOS compatibility and separately approve increased-memory entitlement if needed. Physical iPhone benchmarks: peak/sustained RAM, latency, real-time factor, battery, thermals, interruption/AEC, termination, English/multilingual quality, names/numbers and faithful backend responses. Agree measurable thresholds with owner before release. Feature flag and safe fallback mandatory; no automatic remote audio upload. No production enablement without owner acceptance.

## Handoff checkpoint
Before M3 begins, Claude must cite this directive, reconcile it against the current repository and accepted milestones, identify reusable upstream components, report gaps and propose a sequenced implementation with evidence gates. Do not treat the native demo or theoretical compression savings as production acceptance.
