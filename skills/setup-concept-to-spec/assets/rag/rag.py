#!/usr/bin/env python3
"""Project RAG command line. The work lives in the modules named after each command.

  python3 rag.py save <session-id>   store.save: new lines to the next raw/<N> (pipeline.py save also summarizes,
                                     backs up and refreshes the ledger; hooks use that)
  python3 rag.py verify              verify.verify: every hash and render (exit 1 on mismatch)
  python3 rag.py quickverify         verify.quick_verify: sizes and counts
  python3 rag.py pending <session-id>  store.due: unsaved characters against SAVE_CHARS and time since last save
  python3 rag.py search "<query>" [-k 8] [--before ...] [--no-verify]   search.find over chunks
  python3 rag.py status              one line per raw/<N>
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import search  # noqa: E402
import store  # noqa: E402
import verify  # noqa: E402
from config import INDEX, ROOT, SAVE_CHARS, SAVE_INTERVAL  # noqa: E402


def status():
    for save_dir, manifest in store.manifests():
        print(f"raw/{save_dir.name}: session {manifest['session_id']}, saved {manifest['saved_at']}, "
              f"{manifest['transcript_lines']} lines, {manifest['turns']} turns, {len(manifest['files'])} files")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("save").add_argument("session_id")
    sub.add_parser("verify")
    searcher = sub.add_parser("search")
    searcher.add_argument("query")
    searcher.add_argument("-k", type=int, default=8)
    searcher.add_argument("--before", help="only turns earlier than 'YYYY-MM-DD HH:MM:SS' (KST)")
    searcher.add_argument("--no-verify", action="store_true", help="skip the full verify")
    sub.add_parser("quickverify")
    sub.add_parser("pending").add_argument("session_id")
    sub.add_parser("status")
    args = parser.parse_args()
    if args.command == "save":
        store.save(args.session_id)
    elif args.command == "verify":
        sys.exit(0 if verify.verify() else 1)
    elif args.command == "search":
        if not args.no_verify and not verify.verify():
            sys.exit("verify failed; search refused until raw/ and index/ agree")
        print(search.show(search.find(INDEX, args.query, args.k, args.before), args.query, ROOT / "rag.py"))
    elif args.command == "pending":
        chars, lines = store.unsaved_chars(args.session_id)
        due, reason = store.due(args.session_id)
        last = store.last_save_time(args.session_id)
        print(json.dumps({"unsaved_chars": chars, "lines": lines, "save_chars": SAVE_CHARS,
                          "save_interval_hours": SAVE_INTERVAL.total_seconds() / 3600,
                          "last_save": last.isoformat() if last else None, "due": due, "reason": reason},
                         ensure_ascii=False))
    elif args.command == "quickverify":
        sys.exit(0 if verify.quick_verify() else 1)
    else:
        status()


if __name__ == "__main__":
    main()
