# Put your own corpus in a fork

For normal team documents, use the upload/paste form or your connected agent. [Shared docs base](shared-docs.md)

For structured decisions and their approval status, the operator owns the source records described below. The agent queries them and records cited conclusions. For a first fork, leave the observatory fixture intact so its acceptance checks still have their reference corpus. Import your own sources into a separate SQLite file.

## Import the first decision

Save the following array as `sources.json`. This example describes a fictional community sound archive.

```json
[
  {
    "record_id": "mix-review", "revision": 1, "audience": "field",
    "kind": "decision", "status": "adopted",
    "title": "Listening review before release",
    "body": "Two listeners review the restored mix before release.",
    "source": "Archive editorial register, entry 1",
    "tags": ["audio", "release"]
  }
]
```

```sh
python3 -m knowledge_ledger apply --file sources.json --db archive.sqlite
python3 -m knowledge_ledger discover --tag audio --db archive.sqlite
python3 -m knowledge_ledger read --id mix-review --db archive.sqlite
```

The result contains a full `digest`. An agent can use that value to save a cited note through MCP. A terminal user can do the same by replacing `FULL_DIGEST` below with the value from the read.

```sh
python3 -m knowledge_ledger capture --db archive.sqlite \
  --request-id listening-review-01 --title "Release handoff" \
  --body "Arrange two listeners for the restored mix." \
  --cite mix-review@FULL_DIGEST
```

## Correct a decision

Keep the same `record_id`, use `revision: 2`, and update the text and source label to describe the change. Apply the file again. The batch commits in order or rolls back together. Reapplying identical revisions is safe; changing an existing revision under the same number fails.

```sh
python3 -m knowledge_ledger history --id mix-review --db archive.sqlite
python3 -m knowledge_ledger read --id mix-review --digest FULL_DIGEST --db archive.sqlite
```

The pinned read still returns revision 1. A new handoff that cites it now gets a stale-evidence error. Reopen the current source and reconsider the conclusion before saving.

## Choose what is visible

Use `field` for records available to both audiences and `review` for reviewer-only records. A record keeps its audience and kind throughout its lifetime. Each local MCP process has one configured audience. Launch a review client only for someone who should have that view.

The supported source kind/status pairs are `decision/adopted`, `exception/adopted`, `proposal/draft` and `observation/observed`. When a proposal is adopted, import the decision as its own source with provenance. Agent handoffs carry `handoff/recorded` automatically.

## Withdraw a source

Run this on your sample database when you are finished with the example.

```sh
python3 -m knowledge_ledger withdraw --id mix-review --db archive.sqlite
```

Source reads and reads of handoffs citing it now report the same unavailable result as an unknown ID. Replaying your import preserves the withdrawal. The ledger retains its on-disk history, so control access to the SQLite file and its backups. Keep datasets appropriate for their destination when publishing a fork.
