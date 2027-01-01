# Enablement Tagger MCP

[![tests](https://github.com/mischegoss/enablement-tagger-mcp/actions/workflows/tests.yml/badge.svg)](https://github.com/mischegoss/enablement-tagger-mcp/actions/workflows/tests.yml)

**Claude tags enablement feedback against your taxonomy. Python keeps the counts honest.**

An MCP server for one job: turning a pile of office-hours questions or survey comments into a report whose numbers you can trust.

## The idea: judgment to the model, determinism to code

If you ask an LLM for "the top themes in these 500 comments," the numbers are guesses and nothing is saved. You can't check the result, rerun it, or compare it with last month.

Some work needs judgment, and some needs to come out the same every time. LLMs are only good at the first. So this server splits the work:

| Claude does (judgment) | Python does (deterministic) |
|---|---|
| Reads each comment and decides what it's about | Checks every tag against the taxonomy |
| | Enforces the rules (every category tagged, one tag where only one is allowed) |
| | Stores every decision |
| | Counts and calculates percentages |
| | Removes emails and phone numbers |
| | Refuses files outside the data folder |
| | Logs every tool call |

Every number in the final report is computed by Python from the stored tags, and every tag can be traced to the comment it describes.

## How it works

Five tools, used in order:

```
get_taxonomy -> import_csv -> get_untagged_items -> tag_items -> tag_summary
                              ^                        |
                              +-- repeat until none left
```

| Tool | What it does |
|---|---|
| `get_taxonomy` | Returns the categories and tag definitions Claude must use |
| `import_csv` | Loads one text column from a CSV in `data/`, with personal details removed |
| `get_untagged_items` | Hands Claude the next batch of comments that need tags, including any that no longer fit after a taxonomy change |
| `tag_items` | Validates and saves Claude's tags. Rejects invalid ones with a reason |
| `tag_summary` | Counts per tag. The only numbers that belong in a report |

Each tool carries a label that tells the connecting app what it does. Three only read (`get_taxonomy`, `get_untagged_items`, `tag_summary`), `import_csv` only adds, and `tag_items` can overwrite, because re-tagging replaces old tags. Labels are hints, not security. The [guardrails](#guardrails) do the enforcing.

## What the server offers

MCP servers can offer three things, each started by someone different. This one uses all three:

| MCP feature | Who starts it | What's here |
|---|---|---|
| **Tools** | Claude | The five above |
| **Resource** | You, or the app you use | `tagger://taxonomy`: the categories and definitions, to open and read. Nothing can write to it |
| **Prompt** | You | `tag_feedback`: runs the whole workflow on one file, then stops and lists the close calls for you to check |

The taxonomy is both a tool and a resource on purpose. The tool makes sure Claude can always get the rules. The resource lets a person open the same rules without asking Claude.

## See it run

A real run in Claude Code on the 40 sample questions.

**The server connects, with its five tools.**

![Claude Code's MCP server list showing enablement-tagger connected with 5 tools](docs/images/02-mcp-connected.png)

**One prompt imports and tags everything.** Claude called the server five times. One call failed, and Claude recovered on its own; the [audit log](#checking-the-results) records which call it was. All 40 questions were tagged and none were rejected.

![Claude Code importing and tagging the sample, then showing a table of topic counts and percentages](docs/images/03-tagging-run-topics.png)

**Claude points out the tags that were judgment calls,** which is where a person's review matters most. See [Human in the loop](#human-in-the-loop).

![The follow-up counts table, followed by Claude's list of tags it flagged for a person to check](docs/images/04-tagging-run-follow-ups.png)

## Human in the loop

Claude does the reading. People keep control of three things:

1. **A person owns the taxonomy.** Claude has no tool that can change `taxonomy.json`. Only a person editing the file can add, rename, or remove a tag. When the taxonomy changes, any comment whose tags no longer fit (a renamed tag, a new category) automatically goes back into the `get_untagged_items` queue, and `tag_summary` lists any old tags under `retired_tags_still_in_use`. Nothing quietly drops out of the counts.
2. **A person approves the actions.** MCP clients like Claude Desktop and Claude Code ask before running a tool by default. Keep that on, especially for `import_csv`, so you see which file is being loaded.
3. **A person checks the results before they're shared.** The `tag_feedback` prompt tells Claude to stop after the counts and list the tags that were close calls. `tag_summary` says whether tagging is `complete`. Every tag is stored, so you can spot-check a random sample and read the audit log. See [Checking the results](#checking-the-results). To correct a tag, tell Claude the item ID and the right tags; re-tagging replaces the old ones.

What's *not* built yet: a recorded review status for each tag ("a person checked this"). That's first on the list under [What I'd add next](#what-id-add-next).

## Guardrails

Each one is enforced in code, so it holds even if Claude is confused or the comment text tries to manipulate it.

- **Only real tags:** a tag not in the taxonomy is rejected with a reason.
- **Complete classifications:** every item needs a tag from every category, and single-choice categories take exactly one. An item can't be "tagged" with nothing and vanish from the counts.
- **One rule for "done":** the same check that validates Claude's tags decides what still needs tagging, so "valid" and "done" can never disagree, even after the taxonomy changes.
- **Data minimization:** only the one text column is stored. Names, emails, and IDs in other columns never reach the database or the model.
- **Redaction:** email addresses and phone numbers in the text are replaced before storage.
- **Folder confinement:** the server reads only from `data/`. `..`, absolute paths, and symlinks pointing outside it are refused.
- **Size limits:** files over 5,000 rows are refused outright rather than partially loaded, and Claude reads or tags at most 100 comments per call.
- **No silent mismatches:** re-importing the same file is a no-op, but a *changed* file under the same name is refused. Matching rows by position would attach old tags to different comments.
- **Audit log:** every tool call is recorded with its arguments and whether it worked. No tool takes comment text as an argument, so the log doesn't copy the data.
- **Fail loudly:** a malformed taxonomy, a duplicate tag name, or a non-UTF-8 file gets a clear error, never a silent wrong answer.

## What's in the repo

| File | What it is |
|---|---|
| `server.py` | The MCP server: five tools, one resource, one prompt, and the guardrails, commented for a walkthrough |
| `taxonomy.json` | The categories and tag definitions. Edited by people only |
| `data/` | Where CSVs go. Only the fictional sample is committed |
| `tests/test_server.py` | Tests for every guardrail and MCP feature, run through a real MCP client |
| `docs/images/` | Screenshots used in this README |
| `.github/workflows/tests.yml` | Runs the tests on every pull request |
| `requirements.txt`, `requirements-dev.txt` | Pinned dependencies to run the server, and to run the tests |

## Setup

Requires Python 3.10+.

```bash
git clone https://github.com/mischegoss/enablement-tagger-mcp
cd enablement-tagger-mcp
python3 -m venv .venv            # Windows: py -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

**Claude Code:**

```bash
claude mcp add enablement-tagger -- /full/path/to/.venv/bin/python /full/path/to/server.py
```

On Windows, the Python path is `\full\path\to\.venv\Scripts\python.exe`.

**Claude Desktop:** add this to `claude_desktop_config.json` (Settings → Developer → Edit Config), then restart:

```json
{
  "mcpServers": {
    "enablement-tagger": {
      "command": "/full/path/to/.venv/bin/python",
      "args": ["/full/path/to/server.py"]
    }
  }
}
```

## Try it

The repo includes 40 fictional office-hours questions in `data/sample_office_hours_questions.csv`.

> Import sample_office_hours_questions.csv (the text is in the "question" column) and tag everything.

> Which topics come up most, and which ones most often need a guide?

Or run the built-in prompt, which does both and ends with a list to check. In Claude Code, type:

```
/mcp__enablement-tagger__tag_feedback sample_office_hours_questions.csv question
```

The first value is the file name, the second is the column that holds the text.

To use your own data, put a CSV in `data/` and tell Claude the file name and which column holds the text. If the file changes later, save the new version under a new name. To start over, delete `enablement.db`.

## Checking the results

Before you share a report, spot-check a random sample of tagged comments, and look at what was called. Both commands work on macOS and Linux. On Windows, open `enablement.db` in a free viewer such as [DB Browser for SQLite](https://sqlitebrowser.org) and run the same queries.

```bash
# 10 random tagged comments, with their tags
sqlite3 enablement.db "SELECT i.item_id, i.text, group_concat(t.tag, ', ') FROM items i JOIN item_tags t USING (item_id) GROUP BY i.item_id ORDER BY random() LIMIT 10;"

# The 20 most recent tool calls
sqlite3 enablement.db "SELECT at, tool, outcome FROM audit_log ORDER BY id DESC LIMIT 20;"
```

## Customizing the taxonomy

`taxonomy.json` has an optional `about` note and a set of categories. Each category has a `description`, a `multi_select` setting (`true` = several tags allowed, `false` = exactly one), and its `tags` with a definition for each.

- **Clear definitions mean consistent tagging.** Claude tags by the definitions, not the tag names.
- **Tag names must be unique across categories.** The server checks this and refuses a taxonomy that breaks it.
- **You can change it at any time.** Comments whose tags no longer fit go back into the queue automatically.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests also run automatically on every pull request, on Python 3.10 and 3.13, through GitHub Actions (`.github/workflows/tests.yml`).

The 30 tests cover each guardrail above, plus the resource, the prompt, and the tool labels, through a real MCP client, the same way Claude calls the server. Each test was checked by breaking the thing it covers and confirming the test fails.

![pytest output: collected 30 items, 30 passed](docs/images/01-tests-pass.png)

## Data handling

- **What leaves your machine:** the comment text Claude reads goes to the model provider under the terms of your Claude account. Use an account your organization has approved for the data.
- **What's stored:** `enablement.db` holds the redacted comment text, the tags, and the audit log. Deleting it erases everything the server stored. Your original CSV in `data/` is never changed, so it still contains whatever it had, names and emails included. Delete it separately when you're done.
- **What's never committed:** `.gitignore` keeps your data files and the database out of Git. Only the fictional sample is tracked.
- **Employee feedback:** check with Legal or Privacy before analyzing it. Survey comments that were promised anonymity need extra care, even with names removed.

## Limitations

- **Tagging is judgment, so it can vary.** Run it twice and Claude may tag a few comments differently. Once a tag is stored, everything after it (validation, counts, the log) is deterministic and traceable, and a person can check or correct any single tag.
- **Redaction catches emails and phone numbers, not names** or other details that identify someone from context.
- **Built for one person on one machine.**

## What I'd add next

Deliberately left out to keep this to one job:

1. **Review status:** record which tags a person has checked, and report the reviewed share in `tag_summary`.
2. **Provenance:** store which model and which taxonomy version produced each tag.
3. **Export:** a CSV of comments and tags for review, with spreadsheet-formula escaping.
4. **Small-group suppression:** hide counts under 5 so survey reports can't single anyone out.
5. **Retention and deletion:** expire old data automatically.
6. **Team use:** SSO, roles, a managed database, and audit logs sent to a central system.

## License

[MIT](LICENSE). Use it, change it, share it.
