# Upgrade an existing team connection

A teammate opens a fresh chat and asks how many carriers to bring for 18 samples. Their Codex plugin tells the agent to check the team catalog before opening a workspace procedure with the same name. The ledger host runs the published calculator and returns its result and revision. The teammate needs no JavaScript installation.

## Host operator

Update your existing checkout to the reviewed release through your normal Git workflow. Keep any fork changes. Use the **same virtual environment and SQLite database** as the existing forced SSH commands or local connector. For example, from the updated checkout:

```sh
.venv/bin/python -m pip install --upgrade '.[mcp]'
.venv/bin/knowledge-ledger list-skills --db /path/to/existing/team.sqlite --limit 1
```

Use `-e '.[mcp]'` if you maintain an editable installation. The catalog adds its tables to the existing database. The listing is a quick operator check of the upgraded package and existing data. Existing stdio server processes run the code they already loaded. A new connection starts the upgraded server.

A reader can load and run a published method. To allow a teammate to draft methods, an operator adds `--allow-skill-authoring` to that teammate's existing forced SSH command, which must already identify the member. Keep its other arguments. Opening a new connection picks up the changed grant. The operator still reviews the exact draft and publishes or withdraws through the CLI. For immediate removal of an active SSH session's access, the host operator must also terminate that session. [Shared-host setup](shared-host.md)

On a **local** installation the OS user who controls the ledger file acts as the operator. To add draft rights to an existing named local participant, use:

```sh
python3 plugins/team-knowledge/connect.py --enable-local-authoring
```

This changes one field in the saved connection. Its database, Python interpreter, member, client label and document-sharing choice are preserved. An old profile using the generic `local` identity needs a named local participant first. A shared-host user needs the grant on their SSH key.

## Previously installed Codex plugin

For an enabled plugin installed using this repository's local-marketplace instructions, update the registered checkout to the reviewed release on the employee device. Preserve local Git changes in the usual way. From that checkout run:

```sh
python3 plugins/upgrade_codex.py
```

The helper verifies the selected marketplace and both packages, then uses the native `codex plugin add team-knowledge@agent-knowledge-ledger` command to replace version 1.0.0 with 1.1.0. Running it again on the current unmodified release is safe. Codex removes its previous plugin cache during replacement. If the old cache has local changes, the helper keeps it in place and identifies it for review. Save the differences, reconcile any intended changes into the maintained fork, and restore the old cached release before updating. The helper also leaves disabled plugins, unknown versions and modified marketplace packages alone. A fork publisher distributing different bytes must review and version its package and update the helper's release digests. The helper is for this checkout's local marketplace. A different plugin source or host can have a different update mechanism.

Open a **fresh chat**. The existing connection retains its settings. On an author-enabled connection the chat discovers draft tools. An ordinary reader sees the published skill and calculator tools. The setup helper places a marked paragraph in the effective Codex user instructions so a fresh chat receives the catalog-first rule before it chooses a skill. The paragraph applies when Team Knowledge is enabled in the chat. The plugin carries the more detailed workflow. Raw native `codex plugin add` installs the plugin alone; run the helper once for the early instructions. A fresh installation can use `python3 plugins/upgrade_codex.py --install` for both steps. [Codex instruction discovery](https://developers.openai.com/codex/guides/agents-md/) For another MCP client, the ledger advertises the discovery rule at server initialization; how prominently that client presents server instructions depends on the host.

The plugin defines no native hooks, and the tested macOS Codex CLI opened no hook-trust prompt. The model used the two authoring tools under that CLI’s normal policy in its disposable author profile. The evaluation did not exercise desktop approval dialogs. The helper honors `CODEX_HOME` and a nonempty `AGENTS.override.md`. It preserves other text and file permissions, saves a private backup, and leaves a locally edited routing block for review. The connection settings stay in place. After disabling or removing the plugin, the conditional instructions are inactive. To remove the unchanged marked paragraph as well, run `python3 plugins/upgrade_codex.py --remove-routing`. Updating a team method later takes one operator publication. An already connected reader can load and run that revision on the same connection. [Draft, review and publication commands](shared-skills.md)

## What the native evaluation checked

The test prepares its own 0.2.1 host, SQLite database and Codex profile from the public baseline. It publishes a text-only skill, installs native plugin 1.0.0 and reads that skill. It upgrades the **same interpreter and database**, exercises the native cache replacement, opens a fresh chat and verifies its tool list and loaded skill bytes independently. An old reader stays a reader. Its original text-only skill digest and user guidance survive. The test runs on a POSIX host with Python 3.11+, a compatible Codex CLI, a Git checkout containing the baseline commit and package-index access to create temporary environments.

The model portion uses two separate temporary participant profiles. Its author asks Codex to draft a carrier-count calculator. The operator fixture reviews the actual files and publishes revision 1. The author then asks for a draft based on that publication and gives a second instruction to revise its calculator. The operator publishes revision 2. A held-open native reader connection spans these publications and withdrawal.

| Real model request | Observed behavior in the fictional observatory |
| --- | --- |
| Use carousel-load for 18 samples | Fresh Codex chats called the team calculator. Revision 1 held five samples per carrier and returned **4 carriers**. Revision 2 held seven and returned **3**. The workspace procedure with the same name specified **18**. |
| Use carriage-plan for 18 samples | The team procedure referred to carousel-load. The agent looked up the referenced procedure in the catalog and ran revision 2. |
| Use the workspace copy of carousel-load | The agent opened the selected workspace procedure and reported **18**. |
| Use label-pairing | The catalog lookup missed. The agent opened the outside method, attributed it to the workspace and reported **violet**. |
| Use carousel-load after operator withdrawal | The exact catalog lookup reported withdrawal. The agent stopped. The persistent native reader also received a rejection when it attempted the withdrawn invocation. |

A pre-change model run with a 1.0.0 plugin had a text-only team carousel-load procedure specifying five samples per carrier. The same-name workspace skill specified one sample per carrier. For 12 samples the model opened the workspace file first and answered **12**. The team answer was **3**. A scope-controlled retry with 1.1.0 and the same old host consulted the catalog and answered **3**. The full upgrade run above exercised the actual calculator backend. A later test using the new description and MCP instructions alone sometimes opened an outside file before checking a genuine catalog miss. The setup helper therefore also installs the early profile instructions. The final evaluation repeats the fallback in separate fresh chats and checks that the catalog response completed before the outside file was opened. These observations describe specific native CLI/model runs on macOS. Windows, other models, other hosts and remote employee devices require separate qualification.

The public receipt includes the model-written files for both revisions, the published digests, the relevant tool order and outputs. The offline verifier recomputes each digest and checks that the actual calculator responses used the corresponding release and matched the independent counts. [Native model receipt](../examples/native-calculator-run.json)

```sh
python3 evals/native_calculators.py --verify-recorded --report examples/native-calculator-run.json
python3 evals/native_calculators.py --report /tmp/native-upgrade.json
python3 evals/native_calculators.py --model MODEL --report /tmp/native-model-run.json
```

Only the last command calls a model and uses model tokens. Set `--codex` if the compatible CLI is outside PATH. The model run copies an existing file-backed Codex login into its temporary profiles, then removes them. Use `--auth-file` to select that file. The native-only upgrade check does not need a login. The developer fixture creates temporary participants and performs operator publication and withdrawal on its disposable database. Employees use their own identities and operators on their own host.
