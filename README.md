# Agent Knowledge Ledger

[![Verification](https://github.com/supermikol/agent-knowledge-ledger/actions/workflows/verify.yml/badge.svg)](https://github.com/supermikol/agent-knowledge-ledger/actions/workflows/verify.yml) · [MIT licensed](LICENSE)

I built a shared knowledge base so a teammate using a different AI assistant can pick up where I left off. Their agent can find my handoff, check the source revisions behind it and add its own update. I don’t have to forward my chat or rebuild the context for them.

In the public demo, an outgoing observatory operator asks Codex to brief the next shift. Codex leaves one question open. Later, a guided client using Apple’s on-device language model finds that note, checks a new operating decision and saves the answer for the incoming shift lead. The people and records are fictional. Both agents made real tool calls against the ledger.

In the full system, agents leave shared action logs of findings, decisions and open questions. Teammates’ agents can also consult the same source documents and load reviewed team procedures as shared skills. WeKnora stores and indexes the text. The knowledge service controls who can read it and tracks which source revision or skill release is current. [WeKnora](https://github.com/Tencent/WeKnora)

This standalone fork runs locally on SQLite with full-text search. It exposes five Model Context Protocol (MCP) tools for finding evidence and saving cited handoffs, and includes one portable handoff skill.

**[Follow a handoff across two agents](doc/collaboration.md)** · **[Explore the architecture](doc/architecture.md)** · **[Connect your agent](doc/agent-client.md)**

## Try the handoff

Use Python 3.11+ with SQLite FTS5. The replay runs offline using only the standard library.

```sh
git clone https://github.com/supermikol/agent-knowledge-ledger.git
cd agent-knowledge-ledger
python3 examples/replay_collaboration.py
```

| At the fictional observatory | What passes to the next person |
| --- | --- |
| **The outgoing operator** asks their agent to brief the next shift. | It records the adopted calibration intervals and an open question. The only rain evidence is a log of one interrupted session. |
| **Between shifts**, a source owner records a wet-weather decision. | The new source specifies a 20-minute interval during heavy rain while tracking continues. The original handoff still shows what the outgoing operator knew. |
| **The incoming shift lead** asks their own agent to pick up the work in a fresh chat. | The agent locates the earlier note, checks the new source and saves a separate, cited update. |

The replay reconstructs both agents' saved contributions and verifies their exact digests. On a supported Mac, you can also [run the incoming agent live](examples/apple/README.md) and inspect the Swift client that calls the ledger. To explore the original evidence from a terminal, start with a fresh field database.

```sh
python3 -m knowledge_ledger seed --db field.sqlite
python3 -m knowledge_ledger search --db field.sqlite --query "calibration cadence"
python3 -m knowledge_ledger history --db field.sqlite --id cadence-rule
```

## Where the engineering lives

| Design question | Implementation |
| --- | --- |
| Can the model look beyond the first hit? | Independent text search and tag discovery return leads. Exact reads expose the full text, provenance, status and revision. |
| Can a hidden document displace a visible result? | Each audience has its own full-text index. Ranking and page bounds operate over visible records. |
| What happens if the source changes while the agent is writing? | One transaction compares every cited digest with its current source before committing the handoff. A stale write fails so the agent can read the change. |
| What survives a retry or withdrawal? | An identical request returns its original receipt. A conflicting retry fails. Withdrawing evidence also hides handoffs that depend on it, including after a source import is replayed. |

For two laptops, each teammate can use their own SSH identity to reach one operator-hosted ledger. A field client and a review client can share a handoff while keeping review-only sources out of the field view. The [shared-host setup](doc/shared-host.md) describes the tested connection and its trust assumptions.

## Evaluate it or fork it

```sh
python3 evals/run.py
```

Seven end-to-end scenarios exercise the CLI across fresh processes. A separate SDK evaluation opens real MCP connections, saves a handoff and reads it after restart. The repository includes the prompts, selected tool calls and source revisions for both sides of the handoff. See the [evaluation and replay guide](doc/evaluation.md).

To use your own records, start with the [fork guide](doc/fork-guide.md). It walks through importing a source, correcting it without breaking old citations, and withdrawing it. To give an agent the same reading and capture workflow, use the [portable skill](skills/evidence-handoff/SKILL.md).
