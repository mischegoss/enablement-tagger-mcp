"""Human-only administration for the Enablement Tagger.

These actions are deliberately NOT exposed as MCP tools, so the model can't
perform them, even if text it reads tells it to. Every action is audit-logged.

    python admin.py proposals                 # list pending tag proposals
    python admin.py approve <tag>             # add a proposed tag to taxonomy.json
    python admin.py reject <tag>
    python admin.py mark-reviewed <item_id>...# record that a person checked these tags
    python admin.py purge                     # apply retention now (safe to schedule with cron)
    python admin.py audit [--limit N]         # show recent audit entries
    python admin.py verify-audit              # check the audit log's hash chain
    python admin.py hash-id <raw id>          # find an item by its original row ID
"""

from __future__ import annotations

import argparse
import json
import sys
from contextlib import closing

import server


def list_proposals(status: str = "pending") -> list[dict]:
    with closing(server._open()) as conn:
        return [dict(r) for r in conn.execute(
            "SELECT tag, category, definition, reason, proposed_at FROM proposed_tags WHERE status = ? ORDER BY proposed_at",
            (status,),
        )]


def _decide(tag: str, approve: bool) -> dict:
    with closing(server._open()) as conn, conn:
        p = conn.execute("SELECT * FROM proposed_tags WHERE tag = ? AND status = 'pending'", (tag,)).fetchone()
        if not p:
            raise SystemExit(f"No pending proposal for '{tag}'.")
        if approve:
            taxonomy = server.load_taxonomy()
            if p["category"] not in taxonomy["categories"]:
                raise SystemExit(f"Category '{p['category']}' no longer exists in the taxonomy.")
            taxonomy["categories"][p["category"]]["tags"][tag] = p["definition"]
            server.TAXONOMY_PATH.write_text(json.dumps(taxonomy, indent=2) + "\n")
        conn.execute(
            "UPDATE proposed_tags SET status = ?, decided_at = ?, decided_by = ? WHERE tag = ?",
            ("approved" if approve else "rejected", server._now(), server.ACTOR, tag),
        )
    result = {"tag": tag, "category": p["category"], "definition": p["definition"]}
    server.audit("admin:approve_tag" if approve else "admin:reject_tag", result, "ok")
    return result


def approve_tag(tag: str) -> dict:
    return _decide(tag, approve=True)


def reject_tag(tag: str) -> dict:
    return _decide(tag, approve=False)


def mark_reviewed(item_ids: list[int]) -> int:
    marks = ",".join("?" * len(item_ids))
    with closing(server._open()) as conn, conn:
        updated = conn.execute(
            f"""UPDATE items SET review_status = 'human-reviewed', reviewed_by = ?, reviewed_at = ?
                WHERE tagged_at IS NOT NULL AND item_id IN ({marks})""",
            [server.ACTOR, server._now(), *item_ids],
        ).rowcount
    server.audit("admin:mark_reviewed", {"item_ids": item_ids, "updated": updated}, "ok")
    return updated


def purge() -> dict:
    with closing(server._open()) as conn:
        return server.purge_expired(conn)


def recent_audit(limit: int = 20) -> list[dict]:
    with closing(server._open()) as conn:
        rows = conn.execute(
            "SELECT seq, at, actor, client, action, outcome, args, detail FROM audit_log ORDER BY seq DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Enablement Tagger administration (human-only).")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("proposals", help="list tag proposals")
    p.add_argument("--status", default="pending", choices=["pending", "approved", "rejected"])
    sub.add_parser("approve", help="approve a proposed tag").add_argument("tag")
    sub.add_parser("reject", help="reject a proposed tag").add_argument("tag")
    sub.add_parser("mark-reviewed", help="mark tagged items as human-reviewed").add_argument(
        "item_ids", nargs="+", type=int)
    sub.add_parser("purge", help="apply the retention period now")
    a = sub.add_parser("audit", help="show recent audit entries")
    a.add_argument("--limit", type=int, default=20)
    sub.add_parser("verify-audit", help="check the audit log hash chain")
    sub.add_parser("hash-id", help="hash a raw row ID to find its item").add_argument("raw_id")
    args = parser.parse_args(argv)

    if args.command == "proposals":
        out = list_proposals(args.status)
    elif args.command == "approve":
        out = approve_tag(args.tag)
    elif args.command == "reject":
        out = reject_tag(args.tag)
    elif args.command == "mark-reviewed":
        out = {"updated": mark_reviewed(args.item_ids)}
    elif args.command == "purge":
        out = purge()
    elif args.command == "audit":
        out = recent_audit(args.limit)
    elif args.command == "verify-audit":
        out = server.verify_audit()
    else:
        out = {"external_id": server.hash_id(args.raw_id)}
    json.dump(out, sys.stdout, indent=2)
    print()
    if args.command == "verify-audit" and not out["intact"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
