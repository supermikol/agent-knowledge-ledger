# Public edition scope

A developer evaluating agent memory should be able to run an investigation, inspect the exact evidence that influenced an answer, connect a model of their choice, and replace the sample corpus without company infrastructure.

The primary user is a developer forking the project. The local operator imports source records and selects the audience. A tool-using agent investigates changing decisions and saves a handoff when that work calls for one. The next session can verify the same evidence independently.

Acceptance requires a zero-key local walkthrough, a genuine stdio MCP round trip, revision-aware reads, permission-scoped retrieval, and a retry-safe handoff that disappears when its evidence is withdrawn. Every published example must use synthetic data. Claims about model behavior must identify which run they refer to, the available evidence, and how to verify it.

The two-audience design assumes trusted local storage and operator-controlled process launch. A hosted service would need authenticated identities, independent deployment isolation, backups and a new access model suited to its users. The public edition publishes no production configuration.
