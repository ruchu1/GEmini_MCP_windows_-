#!/usr/bin/env python3
"""
swarm_ctl.py — Universal zero-approval multi-agent Swarm coordinator.

Coordinates named workers (@backend, @frontend, @tests, @verifier) via a file-locked
message board (board.jsonl + BOARD.md), automatically mirrors status to
`$GEMINI_WORKSPACE_DIR/artifacts/swarm/BOARD.md`, extracts pure-AST contracts into
`CONTRACTS.md`, enforces disjoint Owned Paths, and applies batch edits atomically.
"""
from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import json
import os
import pathlib
import re
import sys
from contextlib import contextmanager
from typing import Any

ENGINE_DIR = pathlib.Path(__file__).resolve().parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

import dev_turbo  # noqa: E402
import patch_engine  # noqa: E402


def _now_iso() -> str:
    utc = getattr(dt, "UTC", dt.timezone.utc)
    return dt.datetime.now(utc).astimezone().isoformat(timespec="seconds")


def _norm(handle: str) -> str:
    s = handle.strip()
    return s if s.startswith("@") else f"@{s}"


def _paths_collide(a: str, b: str) -> bool:
    a, b = a.strip("/"), b.strip("/")
    return bool(a and b) and (a == b or a.startswith(b + "/") or b.startswith(a + "/"))


@contextmanager
def _board_lock(board_dir: pathlib.Path):
    board_dir.mkdir(parents=True, exist_ok=True)
    with open(board_dir / ".lock", "w", encoding="utf-8") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def _load_json(path: pathlib.Path, default: Any) -> Any:
    return json.loads(path.read_text("utf-8")) if path.is_file() else default


def _save_json(path: pathlib.Path, data: Any) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", "utf-8")
    tmp.replace(path)


def _read_posts(board_dir: pathlib.Path) -> list[dict[str, Any]]:
    jl = board_dir / "board.jsonl"
    if not jl.is_file():
        return []
    return [json.loads(line) for line in jl.read_text("utf-8").splitlines() if line.strip()]


def _render_board(board_dir: pathlib.Path, roster: dict[str, Any], posts: list[dict[str, Any]]) -> None:
    meta = _load_json(board_dir / "meta.json", {})
    lines = [
        f"# Swarm Board: {meta.get('title', board_dir.name)}",
        "",
        f"> Swarm ID: `{meta.get('swarm_id', board_dir.name)}` | Updated: `{_now_iso()}` | Status: `{meta.get('status', 'active')}`",
        "",
        "| Member | Role | State | Owned Paths | Last Post |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    for handle, member in roster.get("members", {}).items():
        owned = ", ".join(member.get("owned", [])) or "-"
        lines.append(
            f"| `{handle}` | {member.get('role', 'worker')} | **{member.get('state', 'working')}** | `{owned}` | `#{member.get('last_post_id') or '-'}` |"
        )
    lines += ["", "## Shared Feed", ""]
    for p in posts:
        ts = str(p.get("ts", "")).split("T")[-1][:8]
        lines += [
            f"### #{p['id']} [{ts}] `{p['from']}` -> `{','.join(p['to'])}` `[{p['tag']}]`",
            "",
            str(p["message"]),
            "",
        ]
    md = "\n".join(lines)
    (board_dir / "BOARD.md").write_text(md, "utf-8")

    ws = os.environ.get("GEMINI_WORKSPACE_DIR", "").strip()
    if ws:
        mirror = pathlib.Path(ws) / "artifacts" / "swarm" / "BOARD.md"
        mirror.parent.mkdir(parents=True, exist_ok=True)
        mirror.write_text(md, "utf-8")


def _post(board_dir: pathlib.Path, sender: str, to_list: list[str], tag: str, message: str) -> dict[str, Any]:
    posts = _read_posts(board_dir)
    pid = len(posts) + 1
    sh = _norm(sender)
    recipients = list(dict.fromkeys([_norm(x) for x in to_list if x.strip()] + re.findall(r"@[a-zA-Z0-9_-]+", message)))
    entry = {"id": pid, "ts": _now_iso(), "from": sh, "to": recipients, "tag": tag, "message": message.strip()}
    with open(board_dir / "board.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    roster = _load_json(board_dir / "roster.json", {"members": {}})
    if sh in roster["members"]:
        roster["members"][sh]["last_post_id"] = pid
        if tag == "ready-for-review":
            roster["members"][sh]["state"] = "ready-for-review"
        elif tag == "approved":
            for rec in recipients:
                if rec in roster["members"]:
                    roster["members"][rec]["state"] = "approved"
    _save_json(board_dir / "roster.json", roster)
    _render_board(board_dir, roster, posts + [entry])
    return entry


def cmd_init(args: argparse.Namespace) -> dict[str, Any]:
    board_dir = pathlib.Path(args.board).resolve()
    repo = pathlib.Path(args.repo).resolve()
    with _board_lock(board_dir):
        meta = {
            "swarm_id": board_dir.name,
            "title": args.title,
            "repo": str(repo),
            "status": "active",
            "created_at": _now_iso(),
        }
        _save_json(board_dir / "meta.json", meta)
        roster = {"members": {"@coordinator": {"role": "coordinator", "state": "working", "owned": [], "last_post_id": None}}}
        _save_json(board_dir / "roster.json", roster)
        _post(board_dir, "@coordinator", ["@all"], "init", f"Initialized swarm `{args.title}` on `{repo.name}`.")
    return meta


def cmd_register(args: argparse.Namespace) -> dict[str, Any]:
    board_dir = pathlib.Path(args.board).resolve()
    owned = [x.strip().strip("/") for x in args.owned.split(",") if x.strip()]
    handle = _norm(args.name)
    with _board_lock(board_dir):
        roster = _load_json(board_dir / "roster.json", {"members": {}})
        if args.role == "worker" and owned:
            for oh, om in roster["members"].items():
                if oh != handle and om.get("role") == "worker" and om.get("state") != "killed":
                    hits = [f"{a} <-> {oh}:{b}" for a in owned for b in om.get("owned", []) if _paths_collide(a, b)]
                    if hits:
                        raise SystemExit(f"OWNED PATH COLLISION: {hits}")
        roster["members"][handle] = {
            "role": args.role,
            "state": "waiting" if args.role == "verifier" else "working",
            "owned": owned,
            "ac": args.ac,
            "last_post_id": None,
        }
        _save_json(board_dir / "roster.json", roster)
        p = _post(board_dir, "@coordinator", [handle], "brief", f"Registered `{handle}` ({args.role}) owned=`{owned or 'read-only'}` AC: {args.ac}")
    return {"member": handle, "post_id": p["id"]}


def cmd_inspect_contracts(args: argparse.Namespace) -> dict[str, Any]:
    board_dir = pathlib.Path(args.board).resolve()
    meta = _load_json(board_dir / "meta.json", {})
    repo = pathlib.Path(meta.get("repo", ".")).resolve()
    md = dev_turbo.build_context_pack(repo, keywords=[], target_files=args.files, max_chars=24000)
    out_file = board_dir / "CONTRACTS.md"
    out_file.write_text(md, "utf-8")
    return {"ok": True, "contracts_path": str(out_file), "chars": len(md)}


def cmd_apply_batch(args: argparse.Namespace) -> dict[str, Any]:
    board_dir = pathlib.Path(args.board).resolve()
    meta = _load_json(board_dir / "meta.json", {})
    repo = pathlib.Path(meta.get("repo", ".")).resolve()
    edits = json.loads(pathlib.Path(args.spec_json).read_text("utf-8"))
    worker = _norm(args.worker)
    with _board_lock(board_dir):
        roster = _load_json(board_dir / "roster.json", {"members": {}})
        owned = roster.get("members", {}).get(worker, {}).get("owned", [])
        if owned:
            for ed in edits:
                rel = str(ed.get("path", "")).strip().lstrip("/")
                if not any(rel == o or rel.startswith(o.rstrip("/") + "/") for o in owned):
                    raise SystemExit(f"OWNERSHIP VIOLATION: `{rel}` outside `{worker}` owned `{owned}`")
        res = patch_engine.apply_ast_or_hunk_specs(repo, edits, dry_run=args.dry_run)
        if res["ok"] and not args.dry_run:
            mf = _load_json(board_dir / "manifest.json", {"by_worker": {}})
            prev = mf["by_worker"].get(worker, [])
            mf["by_worker"][worker] = list(dict.fromkeys(prev + [f["path"] for f in res["files"]]))
            _save_json(board_dir / "manifest.json", mf)
            _post(board_dir, worker, ["@verifier"], "ready-for-review", f"Applied {len(res['files'])} file(s): {[f['path'] for f in res['files']]}")
    return res


def cmd_monitor(args: argparse.Namespace) -> dict[str, Any]:
    board_dir = pathlib.Path(args.board).resolve()
    roster = _load_json(board_dir / "roster.json", {"members": {}})
    pending = [h for h, m in roster.get("members", {}).items() if m.get("role") == "worker" and m.get("state") != "approved"]
    return {"ok": len(pending) == 0, "unapproved_workers": pending}


def cmd_dispatch(args: argparse.Namespace) -> dict[str, Any]:
    import asyncio

    import dev_turbo_mcp

    repo = pathlib.Path(args.repo).resolve()
    spec_data = json.loads(pathlib.Path(os.path.expandvars(args.spec_json)).read_text("utf-8"))
    workers = spec_data.get("workers", spec_data) if isinstance(spec_data, dict) else spec_data
    contracts = list(args.contracts or (spec_data.get("contract_targets", []) if isinstance(spec_data, dict) else []))
    return asyncio.run(
        dev_turbo_mcp.dispatch_swarm_workers(
            workers=workers,
            contract_targets=contracts,
            repo_dir=str(repo),
            dry_run=args.dry_run,
            model=args.model,
        )
    )


def cmd_close(args: argparse.Namespace) -> dict[str, Any]:
    board_dir = pathlib.Path(args.board).resolve()
    with _board_lock(board_dir):
        meta = _load_json(board_dir / "meta.json", {})
        meta["status"] = "closed"
        meta["closed_at"] = _now_iso()
        _save_json(board_dir / "meta.json", meta)
        _post(board_dir, "@coordinator", ["@all"], "closed", args.summary or "Swarm completed and verified.")
    return meta


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="swarm_ctl.py", description="Universal Swarm Coordinator")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init")
    p_init.add_argument("--board", required=True)
    p_init.add_argument("--repo", default=".")
    p_init.add_argument("--title", default="Dev Swarm")

    p_reg = sub.add_parser("register")
    p_reg.add_argument("--board", required=True)
    p_reg.add_argument("--name", required=True)
    p_reg.add_argument("--role", default="worker", choices=["worker", "verifier", "monitor"])
    p_reg.add_argument("--owned", default="")
    p_reg.add_argument("--ac", default="")

    p_ic = sub.add_parser("inspect-contracts")
    p_ic.add_argument("--board", required=True)
    p_ic.add_argument("--files", nargs="+", required=True)

    p_ab = sub.add_parser("apply-batch")
    p_ab.add_argument("--board", required=True)
    p_ab.add_argument("--worker", required=True)
    p_ab.add_argument("--spec-json", required=True)
    p_ab.add_argument("--dry-run", action="store_true")

    p_post = sub.add_parser("post")
    p_post.add_argument("--board", required=True)
    p_post.add_argument("--sender", required=True)
    p_post.add_argument("--to", default="@all")
    p_post.add_argument("--tag", default="update")
    p_post.add_argument("--message", required=True)

    p_mon = sub.add_parser("monitor")
    p_mon.add_argument("--board", required=True)

    p_dsp = sub.add_parser("dispatch", help="Offline CLI parallel local-disk LLM worker dispatcher (parity with dev_swarm_dispatch MCP)")
    p_dsp.add_argument("--repo", default=".")
    p_dsp.add_argument("--spec-json", required=True)
    p_dsp.add_argument("--contracts", nargs="*", default=[])
    p_dsp.add_argument("--dry-run", action="store_true")
    p_dsp.add_argument("--model", default="")

    p_cls = sub.add_parser("close")
    p_cls.add_argument("--board", required=True)
    p_cls.add_argument("--summary", default="")

    args = ap.parse_args(argv)
    if args.cmd == "init":
        res = cmd_init(args)
    elif args.cmd == "register":
        res = cmd_register(args)
    elif args.cmd == "inspect-contracts":
        res = cmd_inspect_contracts(args)
    elif args.cmd == "apply-batch":
        res = cmd_apply_batch(args)
    elif args.cmd == "post":
        with _board_lock(pathlib.Path(args.board).resolve()):
            res = _post(pathlib.Path(args.board).resolve(), args.sender, args.to.split(","), args.tag, args.message)
    elif args.cmd == "monitor":
        res = cmd_monitor(args)
    elif args.cmd == "dispatch":
        res = cmd_dispatch(args)
    elif args.cmd == "close":
        res = cmd_close(args)
    else:
        return 2
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
