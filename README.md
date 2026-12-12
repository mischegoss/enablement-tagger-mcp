# Enablement Tagger MCP

An MCP server for analyzing and tagging enablement data, such as office-hours questions, Slack threads, survey comments, or support requests.

You load a CSV. Claude reads each item and tags it against a taxonomy you control. The server stores the tags and does all the counting. You can then ask questions like *"Which topics generate the most requests for guides?"* and get answers backed by real counts.

## Why it's built this way

Asking an LLM "what are the top themes in these 500 comments?" has two problems. The counts are estimates, and nothing is saved, so you can't audit the result, rerun it, or compare one month to the next.

This server splits the work:

| Claude does | The server does |
|---|---|
| Reads each item and decides which tags apply | Stores items and tags in SQLite |
| Notices when items don't fit and proposes new tags | Validates tags against the taxonomy, so no invented tags |
| Writes the narrative: themes, examples, recommendations | Computes every count, percentage, and cross-tab |

Every tag can be traced back to a specific item, the model that applied it, the taxonomy version in force at the time, and whether a person has reviewed it.

**Policy is enforced in code, not left to the model's judgment.** Data classification comes from the folder a person puts the file in. New tags stay proposals until a person approves them outside the chat. Every tool call is written to a tamper-evident audit log. Text that Claude reads can try to talk it into something, but it can't change any of these rules.

## Tools (what Claude can do)

| Tool | What it does |
|---|---|
| `get_taxonomy` | Returns the tag categories, definitions, and taxonomy version |
| `propose_tag` | Proposes a new tag. It can't be used until a person approves it with `admin.py` |
| `list_proposed_tags` | Lists proposals by status |
| `import_csv` | Loads a CSV from a classification folder in `data/`. Stores only the columns you allow, hashes row IDs, and redacts emails and phone numbers |
| `list_sources` | Lists imported sources with classification, counts, review progress, and import dates |
| `delete_source` | Permanently deletes a source, its tags, and every export that contains it |
| `get_untagged_items` | Returns the next batch to tag, plus how many remain |
| `tag_items` | Saves tags for up to 100 items and records which model tagged them. Invalid tags are rejected per item |
| `search_items` | Finds items by text, tag, or source |
| `tag_summary` | Counts per tag with small counts hidden, plus review status and taxonomy versions in use |
| `cross_tab` | Counts for each tag pair across two categories, e.g. topic × follow-up, with small counts hidden |
| `export_csv` | Writes a new CSV to `exports/` with tags and provenance. Never overwrites, and escapes spreadsheet formulas |

It also provides a `tag_everything` prompt, which runs the full workflow, and an `enablement://taxonomy` resource.

## Admin commands (what only a person can do)

These live in `admin.py` and are deliberately **not** MCP tools, so Claude can't run them even if text it reads tells it to. Each one is audit-logged.

```bash
python admin.py proposals                  # list pending tag proposals
python admin.py approve prompt-libraries   # add a proposed tag to taxonomy.json
python admin.py reject prompt-libraries
python admin.py mark-reviewed 12 14 31     # record that you checked these items' tags
python admin.py purge                      # apply retention now (schedule with cron)
python admin.py audit --limit 20           # show recent audit entries
python admin.py verify-audit               # check the audit log hasn't been altered
python admin.py hash-id OH-001             # find an item by its original row ID
```

## Setup

Requires Python 3.10+.

```bash
git clone <this repo>
cd enablement-tagger-mcp
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### Connect to Claude Code

```bash
claude mcp add enablement-tagger -- /full/path/to/.venv/bin/python /full/path/to/server.py
```

### Connect to Claude Desktop

Add this to `claude_desktop_config.json` (Settings → Developer → Edit Config), then restart Claude Desktop:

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

Use the virtual environment's Python so the `mcp` package is available. Add an `"env": {...}` block to set any of the [configuration](#configuration) variables.

## Try it

Sample data is in `data/public/sample_office_hours_questions.csv`: 40 fictional questions about AI tools.

> Import public/sample_office_hours_questions.csv. The text is in "question", the ID is in "id", and keep the "channel" column. Then tag everything.

> Which topics most often need a guide or training? Give me two example questions for each.

> What share of requests are access or licensing problems?

> Export the tagged data to november.csv.

The sample is small, so most tags will show as `"<5"` with the default minimum group size. For public, low-risk data like this, set `ENABLEMENT_MCP_MIN_GROUP_SIZE` to `1`.

To use your own data, put the CSV in the folder that matches its classification (`data/public/`, `data/internal/`, `data/confidential/`, or `data/restricted/`) and refer to it as `internal/file.csv`. The server can't read files anywhere else, and by default it refuses `confidential` and `restricted` data.

## Customizing the taxonomy

Edit `taxonomy.json` directly, or approve Claude's proposals with `admin.py`. Each category has:

- `description`: tells Claude how to apply the category
- `multi_select`: `true` allows several tags per item; `false` allows at most one
- `tags`: each tag name and its definition

Claude applies tags based on the definitions, so the quality of the definitions sets the quality of the tagging. Any change to the file changes the taxonomy version. `tag_summary` then reports how many items were tagged under an older version, so you know what to re-tag.

## Tests

```bash
pip install pytest
pytest
```

The 24 tests use a real MCP client over an in-memory transport, so they cover the protocol layer as well as the logic. Most of them target the governance controls. Among other things, they check:
- that the model can't add tags
- that deleted text is gone from the database file
- that formulas are escaped in exports
- that editing the audit log is detected

## Data handling

Read this before you load real data.

### Where data goes

| Location | What's there | Controlled by |
|---|---|---|
| **The model provider** | The text of every item Claude reads, plus any metadata columns you kept | Your Claude account's terms, **not this code** |
| **Chat history** | Whatever Claude read or wrote in the conversation | Your Claude account. `delete_source` can't reach it |
| `enablement.db` | Item text, kept metadata, hashed row IDs, tags, provenance, and the audit log. Unencrypted | Retention, `delete_source` |
| `exports/` | CSV copies you create | Tracked: deleted with their source and by retention |
| `.id_salt` | Secret key used to hash row IDs | You. Keep it out of shared drives |
| GitHub | Only code and the fictional sample. `.gitignore` excludes data, exports, the database, and the salt | `.gitignore` |

The server itself makes no network calls. The model provider is where data leaves your machine, and that's decided by the Claude account the server is connected to. **Run real data only through an account your organization has approved for that data.** For example, connecting the server to a personal account sends the data under consumer terms, not your company's agreement.

### Built-in controls

| Control | What it does | Default |
|---|---|---|
| Classification by folder | The folder a person puts the file in sets its classification. Classifications not on the allowlist are refused | Allows `public`, `internal` |
| Column allowlist | Only columns named in `keep_columns` are stored. Everything else is dropped and never reaches the model | Keeps nothing but the text |
| Hashed row IDs | Row IDs are stored as keyed hashes, so an email or employee ID used as an ID never reaches the model | Always on |
| Redaction | Replaces email addresses and phone numbers in the text, kept columns, notes, and proposed tag definitions | Always on |
| Human-approved taxonomy | Claude can only *propose* tags. A person approves them with `admin.py` | Always on |
| Audit log | Every tool call (success or failure), admin action, and retention purge is logged with actor, client, and redacted arguments. It's append-only and hash-chained | Always on |
| Provenance | Every tagged item records the tagging model, taxonomy version, and review status | Always on |
| Folder confinement | Imports read only from `data/`. Exports write only to `exports/`. Absolute paths, `..`, and symlinks pointing outside are refused | Always on |
| Safe exports | Exports never overwrite existing files, and cells starting with `= + - @` are escaped so spreadsheets don't run them as formulas | Always on |
| Small-group suppression | `tag_summary` and `cross_tab` show counts from 1 to N−1 as `"<N"` | N = 5 |
| Complete deletion | `delete_source` removes items, tags, and exports containing the source. `secure_delete` overwrites the deleted rows in the database file | On request |
| Retention | Items and exports older than N days are deleted on every connection, or on a schedule with `admin.py purge` | Off (`0`) |

### What these controls don't do

- **Classification is only as good as the person filing the data.** The server enforces the folder, not the contents. A confidential file placed in `public/` is treated as public.
- **Redaction doesn't catch names**, project codenames, or anything that identifies someone from context. If your data has free text about specific people, remove or replace it before import, for example with Microsoft Presidio.
- **The audit log is tamper-evident, not tamper-proof.** Triggers block edits and deletes, and `verify-audit` catches any change to past entries. But someone with write access to the file could rebuild the entire chain. For real assurance, ship entries to a log system you don't control, such as a SIEM.
- **The audit log keeps search terms** (with emails and phone numbers redacted). Treat the database file as being at the same sensitivity as the data in it.
- **`tagged_by` is self-reported** by the model. The client name in the audit log comes from the MCP connection.
- **Suppression protects reports, not the data.** Claude still reads every item, and a hidden count can sometimes be worked out from totals. Don't treat this as formal anonymization.
- **Injection guidance is a mitigation, not a guarantee.** That's why the rules above are enforced in code and why approval matters. Keep client approval prompts on for `import_csv`, `export_csv`, `propose_tag`, and especially `delete_source`. Don't run a tagging session with connectors that can send data out (email, Slack, Drive) turned on at the same time.

### Before using real data

1. **Classify the source** and put it in the matching folder. Public office-hours questions are low risk. Anonymous survey comments, support tickets, and HR-adjacent feedback are not.
2. **Confirm the account** the server will run under is approved for that classification.
3. **For employee feedback, check with Legal or Privacy first.** Some jurisdictions require a privacy impact assessment or works council consultation before analyzing employee input with an automated tool. If a survey promised anonymity, quoting individual comments in a shared report may break that promise even with names removed.
4. **Choose `keep_columns` deliberately**, and set `ENABLEMENT_MCP_RETENTION_DAYS` to match your retention policy.
5. **Review a sample** of tags and mark them with `admin.py mark-reviewed` before reporting results. `tag_summary` shows how many a person has checked.
6. **Delete the source** with `delete_source` when the analysis is done.

## Limitations and roadmap

This version is built for one person on one machine. That's the right size for personal enablement analysis. Using it as a team service would take the following:

- **Identity and access.** Run it as a remote server behind company SSO, using the OAuth flow in the MCP authorization spec, with roles for who can import, approve tags, review, and delete.
- **Isolation.** Run it in a container with no network access and only the data and exports folders mounted.
- **Managed storage.** Use a managed database with encryption at rest, retention as a scheduled job, and audit entries forwarded to a SIEM.
- **Supply chain.** Pin dependencies with hashes, and register the server on the organization's approved MCP list so it isn't a shadow server.

Other limits:

- **Tagging is model judgment.** Review before you report.
- **CSV only.** Pulling directly from Slack, survey tools, or ticketing systems would mean adding import tools for those sources.
- **Tested, not audited.** No independent security review has been done.

## Configuration

| Variable | Default |
|---|---|
| `ENABLEMENT_MCP_DB` | `./enablement.db` |
| `ENABLEMENT_MCP_TAXONOMY` | `./taxonomy.json` |
| `ENABLEMENT_MCP_DATA_DIR` | `./data` |
| `ENABLEMENT_MCP_EXPORT_DIR` | `./exports` |
| `ENABLEMENT_MCP_ALLOWED_CLASSIFICATIONS` | `public,internal` |
| `ENABLEMENT_MCP_MIN_GROUP_SIZE` | `5` (set to `1` to turn off) |
| `ENABLEMENT_MCP_RETENTION_DAYS` | `0` (keep until deleted) |
| `ENABLEMENT_MCP_ID_SALT` | Generated into `./.id_salt` on first use |
| `ENABLEMENT_MCP_ACTOR` | Your OS user name |

If you ran an earlier version, delete `enablement.db` before upgrading. The database schema has changed.
