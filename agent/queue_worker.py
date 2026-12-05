"""Private SLS queue worker. Run scan periodically; review locally; submit approved PRs."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
from types import SimpleNamespace

import catalogue_agent as core

REPO = "sureshaniyer-boop/Sri-Lakshmika-Sampada"
REMOTE = "https://github.com/" + REPO + ".git"
FOLDER_MIME = "application/vnd.google-apps.folder"
SKU = re.compile(r"(EL|PE|RB|RW)-[0-9]{3,6}")
REQUIRED = {"P01.jpg", "P02.jpg", "P03.jpg", "product.json"}

def now():
    return datetime.now(timezone.utc).isoformat()

def db_open(root):
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = sqlite3.connect(root / "queue.sqlite3", timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS jobs (
        sku TEXT PRIMARY KEY, folder_id TEXT UNIQUE NOT NULL,
        state TEXT NOT NULL, updated TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '',
        approval TEXT)""")
    db.commit()
    return db

def update(db, sku, state, detail="", approval=None):
    db.execute("UPDATE jobs SET state=?,updated=?,detail=?,approval=? WHERE sku=?",
               (state, now(), detail, approval, sku))
    db.commit()

def row_for(db, sku):
    row = db.execute("SELECT * FROM jobs WHERE sku=?", (sku,)).fetchone()
    if not row:
        raise ValueError("Unknown SKU")
    return row

def draft_path(root, sku):
    if not SKU.fullmatch(sku):
        raise ValueError("Invalid SKU")
    return root / "drafts" / sku

def manifest_digest(draft):
    manifest = core.read_json(draft / "manifest.json")
    product = core.validate_product(manifest["product"])
    if product["id"] != draft.name:
        raise ValueError("Manifest SKU does not match draft")
    expected = {"%s-%s.webp" % slot for slot in core.SLOTS}
    if set(manifest["sha256"]) != expected:
        raise ValueError("Six images required")
    for name, digest in manifest["sha256"].items():
        if core.sha(draft / name) != digest:
            raise ValueError("Image changed: " + name)
    return core.sha(draft / "manifest.json")

def scan(db, root, args):
    config = core.read_json(args.config)
    parent = config["incoming_folder_id"]
    if not re.fullmatch(r"[A-Za-z0-9_-]+", parent):
        raise ValueError("Invalid incoming folder ID")
    if not os.environ.get("OPENAI_API_KEY"):
        raise ValueError("Image API credential not configured")
    refs = config["models"]
    if set(refs) != {"%s-%s" % slot for slot in core.SLOTS} or len(set(refs.values())) != 6:
        raise ValueError("Configure six approved reference IDs")
    drive = core.drive_service()
    # Direct SKU folders only. Upload product.json last as the ready signal.
    folders = sorted((x for x in core.get_children(drive, parent)
                      if x["mimeType"] == FOLDER_MIME and SKU.fullmatch(x["name"])),
                     key=lambda x: x["name"])
    for folder in folders:
        sku, fid = folder["name"], folder["id"]
        if db.execute("SELECT 1 FROM jobs WHERE sku=? OR folder_id=?", (sku, fid)).fetchone():
            continue
        files = core.get_children(drive, fid)
        names = [x["name"] for x in files]
        if not all(names.count(n) == 1 for n in REQUIRED):
            print(sku, "WAITING_FOR_COMPLETE_INPUT")
            continue
        try:
            meta = core.validate_product(json.loads(core.get_file(drive, core.exact_child(files, "product.json"))))
            if meta["id"] != sku:
                raise ValueError("SKU does not match folder name")
        except Exception:
            print(sku, "INVALID_PRODUCT_DETAILS")
            continue
        # Persist reservation BEFORE any billed calls. No automatic paid retries.
        try:
            db.execute("INSERT INTO jobs(sku,folder_id,state,updated) VALUES(?,?,?,?)",
                       (sku, fid, "GENERATING", now()))
            db.commit()
        except sqlite3.IntegrityError:
            db.rollback()
            continue
        try:
            core.generate(SimpleNamespace(config=args.config, folder=fid, drafts=root/"drafts"))
            draft = draft_path(root, sku)
            manifest_digest(draft)
            update(db, sku, "AWAITING_APPROVAL", str(draft / "review.jpg"))
        except Exception as exc:
            update(db, sku, "FAILED", type(exc).__name__ + ": inspect private runtime logs")
            raise
        # One new product maximum per invocation to limit expenditure.
        return
    print("No new complete SKU folders.")

def run_git(cwd, *args):
    return subprocess.check_output(["git", *args], cwd=cwd, text=True).strip()

def run_gh(cwd, *args):
    return subprocess.check_output(["gh", *args], cwd=cwd, text=True).strip()

def submit(db, root, sku):
    row = row_for(db, sku)
    if row["state"] not in ("APPROVED", "SUBMITTING"):
        raise ValueError("Explicit approval required")
    draft = draft_path(root, sku)
    digest = manifest_digest(draft)
    if digest != row["approval"]:
        raise ValueError("Approved manifest changed")
    branch = "catalogue/" + sku.lower() + "-" + digest[:12]
    # Reconcile a prior partial submission before attempting a fresh push.
    update(db, sku, "SUBMITTING", branch, digest)
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "shop"
        run_git(tmp, "clone", "--quiet", "--branch", "main", "--single-branch", REMOTE, str(repo))
        existing = run_gh(repo, "pr", "list", "--repo", REPO, "--head", branch,
                          "--state", "all", "--json", "url,state")
        prs = json.loads(existing)
        if prs:
            state = prs[0]["state"]
            update(db, sku, "PR_MERGED" if state=="MERGED" else "PR_CLOSED" if state=="CLOSED" else "PR_OPEN",
                   prs[0]["url"], digest)
            return
        remote_branch = run_git(repo, "ls-remote", "--heads", "origin", "refs/heads/" + branch)
        if remote_branch:
            # Never trust or automatically adopt an existing unverified remote branch.
            raise RuntimeError("Review branch already exists without a PR; inspect manually")
        # Fail closed for any existing live SKU, including sample entries.
        script = "global.window={};require('./products.js');console.log(JSON.stringify(window.SHOP.products.map(p=>p.id)));"
        live = json.loads(subprocess.check_output(["node", "-e", script], cwd=repo, text=True))
        if sku in live:
            raise ValueError("SKU already exists in live catalogue; use manual change review")
        run_git(repo, "switch", "-c", branch)
        core.publish(SimpleNamespace(approve=True, draft=draft, repo=repo))
        run_git(repo, "add", "--", "products.js", "images/products/" + sku)
        run_git(repo, "-c", "user.name=SLS Catalogue Agent", "-c",
                "user.email=41898282+github-actions[bot]@users.noreply.github.com",
                "commit", "-m", "Add approved catalogue product " + sku)
        run_git(repo, "push", "origin", "HEAD:refs/heads/" + branch)
        url = run_gh(repo, "pr", "create", "--repo", REPO, "--base", "main", "--head", branch,
                     "--title", "Approved catalogue product " + sku,
                     "--body", "Owner-approved six model previews and product metadata. Check catalogue card, price, original material fidelity and all six selectors before merging.")
        update(db, sku, "PR_OPEN", url, digest)
    print(url)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", required=True, help="Private persistent directory outside public repo")
    sub = parser.add_subparsers(dest="command", required=True)
    s = sub.add_parser("scan")
    s.add_argument("--config", required=True)
    sub.add_parser("status")
    for cmd in ("approve", "reject", "submit"):
        action = sub.add_parser(cmd)
        action.add_argument("sku")
    args = parser.parse_args()
    root = Path(args.state_dir).expanduser().resolve()
    # Keep sensitive files away from a Git working tree.
    if any((p/".git").exists() for p in (root, *root.parents)):
        raise ValueError("State directory must be outside a Git repository")
    db = db_open(root)
    try:
        if args.command == "scan":
            scan(db, root, args)
        elif args.command == "status":
            print(json.dumps([dict(r) for r in db.execute("SELECT * FROM jobs ORDER BY updated DESC")], indent=2))
        elif args.command in ("approve","reject"):
            row = row_for(db, args.sku)
            if row["state"] != "AWAITING_APPROVAL":
                raise ValueError("Only pending drafts may be approved or rejected")
            if args.command == "approve":
                digest = manifest_digest(draft_path(root, args.sku))
                update(db, args.sku, "APPROVED", "Owner approved all six previews", digest)
            else:
                update(db, args.sku, "REJECTED", "Owner rejected draft; no publication")
        elif args.command == "submit":
            submit(db, root, args.sku)
    finally:
        db.close()

if __name__ == "__main__":
    main()
