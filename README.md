# Enablement Tagger MCP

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

Every number in the final report comes from a database query, and every tag can be traced to the comment it describes.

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
| `get_untagged_items` | Hands Claude the next batch of comments to tag |
| `tag_items` | Validates and saves Claude's tags. Rejects invalid ones with a reason |
| `tag_summary` | Counts per tag. The only numbers that belong in a report |

## Human in the loop

Claude does the reading. People keep control of three things:

1. **A person owns the taxonomy.** Claude has no tool that can change `taxonomy.json`. Only a person editing the file can add, rename, or remove a tag. When the taxonomy changes, any comment whose tags no longer fit (a renamed tag, a new category) automatically goes back into the `get_untagged_items` queue, and `tag_summary` lists any old tags under `retired_tags_still_in_use`. Nothing quietly drops out of the counts.
2. **A person approves the actions.** MCP clients like Claude Desktop and Claude Code ask before running a tool. Keep that on, especially for `import_csv`, so you see which file is being loaded.
3. **A person checks the results before they're shared.** Every tag is stored, so you can spot-check individual comments before reporting. `tag_summary` says whether tagging is `complete`, and the audit log shows every call that was made.

What's *not* built yet: a recorded review status for each tag ("a person checked this"). That's first on the list under [What I'd add next](#what-id-add-next).

## Guardrails

Each one is enforced in code, so it holds even if Claude is confused or the comment text tries to manipulate it.

- **Only real tags:** a tag not in the taxonomy is rejected with a reason.
- **Complete classifications:** every item needs a tag from every category, and single-choice categories take exactly one. An item can't be "tagged" with nothing and vanish from the counts.
- **One rule for "done":** the same check that validates Claude's tags decides what still needs tagging, so "valid" and "done" can never disagree, even after the taxonomy changes.
- **Data minimization:** only the one text column is stored. Names, emails, and IDs in other columns never reach the database or the model.
- **Redaction:** email addresses and phone numbers in the text are replaced before storage.
- **Folder confinement:** the server reads only from `data/`. `..`, absolute paths, and symlinks are refused.
- **Size limit:** files over 5,000 rows are refused outright rather than partially loaded.
- **No silent mismatches:** re-importing the same file is a no-op, but a *changed* file under the same name is refused. Matching rows by position would attach old tags to different comments.
- **Audit log:** every tool call is recorded with its arguments and whether it worked. No tool takes comment text as an argument, so the log doesn't copy the data.
- **Fail loudly:** a malformed taxonomy, a duplicate tag name, or a non-UTF-8 file gets a clear error, never a silent wrong answer.

## Setup

Requires Python 3.10+.

```bash
git clone https://github.com/mischegoss/sample-mcp
cd sample-mcp
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

**Claude Code:**

```bash
claude mcp add enablement-tagger -- /full/path/to/.venv/bin/python /full/path/to/server.py
```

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

To use your own data, put a CSV in `data/` and tell Claude the file name and which column holds the text. If the file changes later, save the new version under a new name. To start over, delete `enablement.db`.

## Customizing the taxonomy

`taxonomy.json` has categories. Each category has a `description`, a `multi_select` setting (`true` = several tags allowed, `false` = exactly one), and its `tags` with a definition for each. Claude tags by the definitions, so clear definitions mean consistent tagging. Tag names must be unique across categories. The server checks this and refuses a taxonomy that breaks it.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The 21 tests cover each guardrail above, through a real MCP client, the same way Claude calls the server.

## Data handling

- **What leaves your machine:** the comment text Claude reads goes to the model provider under the terms of your Claude account. Use an account your organization has approved for the data.
- **What's stored:** `enablement.db` holds the redacted comment text, the tags, and the audit log. Delete the file to erase everything.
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
