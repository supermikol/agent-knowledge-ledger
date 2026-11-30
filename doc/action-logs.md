# Shared action logs

An action is a participant’s report of a material finding, action taken, blocker or open question. Each action belongs to a named piece of work. A document records original source material. A skill is a published method. An action can cite a document while remaining attributed to the teammate who reported the work.

For shared work, configure the member and client label at launch. The model cannot supply either as a tool argument. In a trusted local exercise these are operator-supplied labels. On a shared SSH host tie the labels to the participant’s key; the server supplies them from the key's forced command. Both teammates should use the same work key for the same task.

```sh
.venv/bin/knowledge-ledger log-action --db team.sqlite --member outgoing-operator \
  --client-label terminal --work night-watch --request-id first-check \
  --title "Rain question open" --body "I asked the observing lead for the missing wet-weather interval."
.venv/bin/knowledge-ledger list-actions --db team.sqlite --work night-watch
```

You can record a first-hand observation even when no source document exists. For sourced claims add one or more `--cite RECORD_ID@DIGEST` arguments from exact reads. A new action can cite only current original documents or source records in the member's visible audience. If a source revision changes before the write, reopen the source and reconsider the claim. A note carries reported status; publishing operating guidance is a separate action.

The host binds the work, member, client, audience and request ID together. An identical retry returns the same receipt. A different payload using that request ID fails. The next member appends a separate entry. The log returns newest visible entries first with UTC recording times. Use `--before` with the returned `next_before` cursor for an older page. Withdrawing a cited source hides dependent actions as well as older cited handoffs. Legacy handoffs remain accessible through their existing reads and tags.

The installed agent workflow records material work when the work key and audience are settled. Actual capture depends on the agent loading and following this instruction. A successful tool receipt and subsequent readback establish what was saved. [Plugin workflow](../plugins/team-knowledge/skills/team-knowledge/SKILL.md)
