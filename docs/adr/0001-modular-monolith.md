# ADR-0001: Modular monolith with adapters

Status: Accepted (directive-approved starting architecture), 2026-12-09

- **Requirement:** small, maintainable harness; interchangeable inference and memory providers.
- **Alternatives:** microservices per concern; agent framework. Rejected: unnecessary infrastructure.
- **Evidence:** directive §5; Haru and Memorilla each expose their own server process, so isolation is
  achieved by adapters talking to those processes, not by splitting Aura.
- **Decision:** one FastAPI process (`server/aura_server`) with packages added per milestone
  (harness, providers, memory, audio, security) only when they contain real code.
- **Consequences:** single deployable (Docker image also serves the web build). Adapters need typed contracts and contract tests.
- **Validation:** CI `backend`, `e2e`, `docker` jobs.
