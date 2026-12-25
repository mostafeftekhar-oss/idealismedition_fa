#!/usr/bin/env python3
"""اسکن خودکار output_books، کپی فایل‌ها به docs/books و تولید docs/catalog.json برای GitHub Pages."""
import json
import shutil
from pathlib import Path

out_dir = Path("output_books")
docs_dir = Path("docs")
books_dir = docs_dir / "books"
books_dir.mkdir(parents=True, exist_ok=True)

books = []
for f in sorted(out_dir.rglob("*.json")):
    try:
        records = json.loads(f.read_text(encoding="utf-8"))
        if not isinstance(records, list) or not records:
            continue
        rel = f.relative_to(out_dir)
        dest = books_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dest)
        done = sum(1 for r in records if r.get("status") in ("ai_reviewed", "ai_draft", "human_verified"))
        books.append({
            "id": str(rel).replace("\\", "/"),
            "author": records[0].get("author", f.parent.name),
            "work": records[0].get("work", f.stem),
            "total": len(records),
            "translated": done,
            "path": "./books/" + str(rel).replace("\\", "/")
        })
    except Exception:
        continue

(docs_dir / "catalog.json").write_text(
    json.dumps({"books": books}, ensure_ascii=False, indent=2), encoding="utf-8"
)
print(f"Updated docs/catalog.json with {len(books)} book(s).")
