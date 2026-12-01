# Prepare a spring email brief with two teammates’ AI agents

The campaign planner has a launch plan for a Friday email with the collection, audience, and an offer still pending. The campaign owner picks up the open question in a fresh chat and leaves a finished brief for review once merchandising has shared the approved offer.

Install the [quickstart environment](../README.md#quickstart), then [create the shared ledger and publish the first campaign-brief skill](../README.md#use-it-with-your-team). Run the operator commands below from the checkout on the host that holds `team.sqlite`.

## Connect the two agents

**On separate laptops**, give each teammate an SSH key for the same host. Set the first key’s command to use `--member campaign-planner --client-label planner-agent` and the second to use `--member campaign-owner --client-label owner-agent`. Both commands need `--audience field --allow-documents` and the same database path. Each teammate can connect their own Codex plugin through their SSH alias or use their agent’s stdio MCP configuration. [Shared-host recipe](shared-host.md) · [Plugin setup](shared-skills.md#connect-a-reader-or-author)

**Under one OS login**, the plugin’s connection setting is shared. For a local trial, use two agent apps or isolated profiles with separate stdio MCP configurations. In each configuration, use the absolute paths to the checkout’s virtual environment and the same database. [Stdio configuration example](agent-client.md)

The planner’s agent launches this command.

```sh
/absolute/path/to/.venv/bin/python -m knowledge_ledger.mcp_server \
  --db /absolute/path/to/team.sqlite --audience field \
  --member campaign-planner --client-label planner-agent --allow-documents
```

The owner’s agent launches its own connection.

```sh
/absolute/path/to/.venv/bin/python -m knowledge_ledger.mcp_server \
  --db /absolute/path/to/team.sqlite --audience field \
  --member campaign-owner --client-label owner-agent --allow-documents
```

## The planner shares the launch plan

Attach the [spring email launch plan](../knowledge_ledger/data/team/spring-email-plan.md) to the planner’s agent, or give it access to that file. Ask it to start the shared brief.

> Upload the attached launch plan to our field team’s docs base with the tag `spring-email`. Use our current campaign-brief skill for the spring email. Under the work key `spring-email`, log what we can already brief and what we still need from merchandising. Cite the plan so the campaign owner can pick this up.

The planner’s entry should give the owner three details to work with. The email is for returning customers, features the Storage Collection, and is planned for Friday. The offer remains open. If the agent cannot read attachment bytes, upload the plan through the [operator’s document form](shared-docs.md#from-the-operators-browser) and ask the agent to use that shared document.

## Merchandising shares the offer and the host updates the skill

Enter the [approved offer](../knowledge_ledger/data/team/spring-email-offer.md) as text in the shared docs. The host can add it for this walkthrough with the command below. Using standard input creates an entered document.

```sh
.venv/bin/knowledge-ledger document add --db team.sqlite --id spring-email-offer \
  --title 'Spring email offer approval' --author merchandising --tag spring-email \
  --format markdown --stdin < knowledge_ledger/data/team/spring-email-offer.md
```

Publish the [second revision of campaign-brief](../knowledge_ledger/data/team/campaign-brief-v2.md) on the ledger host. It asks the owner to cover the audience, send timing, offer scope, and end date, and to call out details still awaiting confirmation.

```sh
.venv/bin/knowledge-ledger publish-skill --db team.sqlite --revision 2 \
  --file knowledge_ledger/data/team/campaign-brief-v2.md
```

## The owner finishes the brief

Start a fresh chat with the owner’s agent. Give it the work key and the task.

> Pick up `spring-email` and finish the campaign brief. Check the action log, our current campaign-brief skill, and the shared docs for this campaign. Save the brief for review under the same work key and cite the documents you used.

The brief should say the Friday email goes to returning customers and promotes **15% off the Storage Collection only, Friday through Sunday**. The planner can reopen the shared work and see the owner’s brief alongside the earlier entry. To open it from the host, run the first command below. Use a citation’s record ID and digest with the second command to read the exact document behind it.

```sh
.venv/bin/knowledge-ledger list-actions --work spring-email --db team.sqlite
.venv/bin/knowledge-ledger read --db team.sqlite --id RECORD_ID --digest DIGEST
```
