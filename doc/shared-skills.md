# Author and use team skills

A teammate asks how many five-minute exposures fit into a 24-minute observing window. Their agent looks up `exposure-window`, opens the current instructions, and sends the two measurements to its published calculator. The example method reserves four minutes for setup, so the host returns **4**. Both teammates use the same publication. [Runnable example](../examples/exposure-window/SKILL.md)

## Connect a reader or author

From a fresh checkout, create the host environment and a local field connection. Keep the database outside the source tree or in its ignored SQLite path.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[mcp]'
.venv/bin/knowledge-ledger init --db team.sqlite
.venv/bin/python plugins/team-knowledge/connect.py --local team.sqlite --member field-operator --client-label codex
python3 plugins/upgrade_codex.py --install
```

The Codex setup command installs the local marketplace plugin and adds its conditional catalog-first rule to the effective Codex profile instructions. It preserves other guidance. [Installed client details](client-skill-upgrade.md)

For separate laptops the operator assigns each participant a key, audience and member label on the shared host. The employee selects their verified SSH alias once. The installation's connection setting lives outside the plugin in `~/.config/agent-knowledge-ledger/connection.json`. A manually configured MCP client can use the same SSH transport. Use one entry per ledger in a client. [Shared-host setup](shared-host.md) · [Other MCP clients](agent-client.md)

To authorize an author, the operator adds `--allow-skill-authoring` to that named participant's server launch. For an existing named local connection, the local operator runs `python3 plugins/team-knowledge/connect.py --enable-local-authoring`. This keeps the selected interpreter, member, client label and document grant. A fresh local connection can include `--allow-skill-authoring` with an explicit `--member`. Document sharing uses the separate `--allow-documents` grant. An existing reader can discover, read and run published methods. Turning on draft authoring adds management of the member's private drafts for that audience. A trusted local operator controls the database, environment and launch configuration.

## Create in a conversation

Ask an author-enabled agent:

> Draft a team method named exposure-window. Given whole minutes available and a positive exposure duration, count how many complete exposures fit after four minutes of setup. Use zero when setup consumes the window. Check that twelve minutes with three-minute exposures gives two. Leave it ready for the observing lead to publish.

The agent saves a private draft and supplies its ID, audience, member and current draft digest. The digest identifies the particular edit the operator will review. The server validates the frontmatter and runs all matching input/expected examples before accepting the save. An author can resume with `list_skill_drafts` and `read_skill_draft`. For an exact example, reference or script, `read_skill_draft_file` retrieves one file using the current draft digest. [File format and runtime limits](calculator-runtime.md)

The operator can try the same workflow from the CLI using the sample files. On a fresh database run:

```sh
.venv/bin/knowledge-ledger create-skill-draft --db team.sqlite --member scheduler \
  --file examples/exposure-window/SKILL.md --files examples/exposure-window/companions.json
.venv/bin/knowledge-ledger read-skill-draft --db team.sqlite --member scheduler \
  --id exposure-window --include-files
```

Inspect the instructions, code and examples. Use the full `digest` from the edit you reviewed; `content_digest` identifies the proposed publication's bytes. Substitute the author and audience from the agent's handoff when publishing a conversational draft.

```sh
.venv/bin/knowledge-ledger publish-skill-draft --db team.sqlite --member scheduler \
  --id exposure-window --expected-digest REVIEWED_DRAFT_DIGEST
.venv/bin/knowledge-ledger run-skill-script --db team.sqlite --id exposure-window \
  --revision 1 --path scripts/window.js --input '{"minutes":24,"exposure":5}'
```

The response includes `output`, `revision`, `path` and the publication `digest`. Ask an ordinary reader the exposure question in their own chat. The plugin checks the authorized catalog first, including references inside another skill. After a genuine catalog miss it can use and identify an outside method. A request that specifically selects an outside method takes precedence. A failed connection or withdrawn team method requires addressing that condition.

## Revise, discard or withdraw

Ask the authoring agent to base a new draft on the current publication. The agent can supply only the skill ID and base revision to copy all published bytes into the draft. The CLI equivalent uses `create-skill-draft --id exposure-window --base-revision 1` with the same database, member and audience. To change the setup allowance to six minutes, change the script and any reference that states the old allowance, retain compatible examples, and check a newly chosen window. A script-only edit also produces a separate release digest even when SKILL.md stays byte-identical. `file_changes` edits individual paths and uses JSON null to remove a file. Alternatively the author can replace the complete `files` map. The server validates the resulting bundle and requires the last draft digest. The operator reviews and publishes the new edit. If another author published first, reread the current release and reconcile the changes in a draft based on that revision.

An open reader connection loads the new publication on its next lookup. The 24-minute window with six minutes of setup now fits **3** five-minute exposures. A run pinned to revision 1 returns a stale error. `read_skill` with a revision retrieves the historical instructions and manifest, and `read_skill_file` pages one file by revision, path and character offset. Old text-only consumers still receive `content`. For a text-only method the original operator command and SHA-256 of the exact SKILL.md bytes remain supported:

```sh
.venv/bin/knowledge-ledger publish-skill --db team.sqlite --revision 1 \
  --file knowledge_ledger/data/team/shift-briefing-v1.md
```

An author can ask their agent to discard their own draft. The CLI equivalent is `discard-skill-draft` with the owner, skill ID and exact draft digest. To take a published skill out of use, the operator runs this command with its actual audience and current revision:

```sh
.venv/bin/knowledge-ledger withdraw-skill --db team.sqlite --audience field --id exposure-window --revision 2
```

Withdrawal closes catalog access to every revision of that name, including execution, historical files and drafts inherited from it. It retains the publication bytes and withdrawal in SQLite. The name stays retired. A scoped exact-name lookup reports the withdrawal; an unrelated audience receives the same empty listing as for an unknown name.

## Upgrade an existing installation

The operator drains old server processes, updates the existing host environment from the selected release and checks the existing database. Readers keep their member bindings and SSH aliases. Codex users refresh the installed workflow once to pick up catalog-first skill selection. Individual team publications then arrive through the existing MCP connection. [Host upgrade](shared-host.md#upgrade-the-host) · [Installed Codex upgrade and verification](client-skill-upgrade.md)
