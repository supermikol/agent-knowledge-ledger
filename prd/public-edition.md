# Public edition scope

A teammate should be able to pick up work from someone using another AI assistant. A fresh conversation must be able to find the earlier contribution, inspect its sources and open questions, and add a separate, evidence-backed update. A developer evaluating the design can run both sides locally and replace the example corpus.

The primary user is a developer forking the project. The operator owns the shared host, contribution settings and skill publication. Teammates contribute to named action logs, share specific uploaded files or directly entered docs, and load the team's current procedures from their own MCP clients. A tool-using agent investigates changing decisions and saves a handoff when that work calls for one. The next session can verify the same evidence independently.

Acceptance requires a zero-key local walkthrough, a genuine stdio MCP round trip, revision-aware reads, permission-scoped retrieval, and a retry-safe handoff that disappears when its evidence is withdrawn. Every published example must use synthetic data. Claims about model behavior must identify which run they refer to, the available evidence, and how to verify it.

The two-audience design assumes trusted local storage and operator-controlled process launch. A hosted service would need authenticated identities, independent deployment isolation, backups and a new access model suited to its users. The public edition publishes no production configuration.

The docs base is one part of the shared workspace. Acceptance requires both teammates to be able to browse action history by work, open original document revisions with their origin intact and distinguish a reported finding from an adopted decision. Publishing a new skill revision must be visible to an already connected agent without reinstalling its plugin. Previously released handoff commands and source pins remain usable.
