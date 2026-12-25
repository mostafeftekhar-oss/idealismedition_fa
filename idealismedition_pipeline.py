#!/usr/bin/env python3
"""
idealismedition_pipeline.py (v2 - Free-Tier Optimized)
خط لوله خودکار، دسته‌ای و قابل ازسرگیری برای ترجمه آثار فلسفی آلمانی به فارسی
مبتنی بر واژه‌نامه german_idealism_glossary.json.

بهینه‌سازی‌های نسخه ۲ (مخصوص بیشترین بازده روی پلن رایگان API):
- ارسال دسته‌ای پاراگراف‌ها (Batching): ارسال ۵ تا ۱۰ پاراگراف در هر درخواست → کاهش ۵ تا ۱۰ برابری مصرف سقف روزانه (RPD)
- بازبینی هوشمند (Smart Review): اجرای پاس دوم (ویراستار) فقط روی دسته‌هایی که اصطلاحات حساس و پردامنه دارند
- نرمال‌سازی املای تاریخی قرن ۱۸ و ۱۹ آلمانی فقط برای تطبیق واژه‌نامه (بدون دستکاری متن اصلی)
- مدیریت خودکار خطای سقف روزانه (429): ذخیره فوری پیشرفت و خروج تمیز تا فردا دقیقاً از همان نقطه ادامه یابد
- بدون نیاز به نصب هیچ کتابخانه خارجی (فقط کتابخانه استاندارد پایتون)

تست بدون نیاز به کلید API:
  python3 idealismedition_pipeline.py --dry-run --input ./input_books --output ./output_books

اجرای واقعی روی پلن رایگان Google AI Studio:
  export LLM_BASE_URL="https://generativelanguage.googleapis.com/v1beta/openai"
  export LLM_API_KEY="YOUR_API_KEY"
  export LLM_MODEL="gemini-2.5-flash"
  python3 idealismedition_pipeline.py --input ./input_books --output ./output_books --delay 5
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

# اصطلاحات پرخطر که در حالت --review-mode smart باعث فعال‌شدن پاس بازبینی می‌شوند
HIGH_RISK_TERMS = {
    "aufhebung", "aufheben", "moment", "wirklichkeit", "realität",
    "verstand", "vernunft", "sittlichkeit", "moralität", "dasein",
    "transzendental", "transzendent", "anstoß", "tathandlung",
    "indifferenz", "ungrund", "glaube", "nihilismus", "besonnenheit",
    "konkret", "abstrakt", "schein", "erscheinung", "salto mortale",
    "unvordenkliche", "potenz", "setz",
}

TRANSLATOR_SYSTEM_PROMPT = """تو مترجم حرفه‌ای آلمانی به فارسی و متخصص فلسفه ایده‌آلیسم آلمانی (کانت، فیشته، شلینگ، هگل، یاکوبی، راینهولد، مایمون و شولتسه) هستی.
یک دسته (Batch) از پاراگراف‌های پی‌درپی با شناسه (id) دریافت می‌کنی.

قوانین مطلق:
1. وفاداری کامل: هیچ بند، قید، نفی چندگانه (nicht un-) یا استدلالی را حذف یا خلاصه نکن. هیچ توضیح اضافه از خودت داخل متن نیاور.
2. پایبندی کامل به واژه‌نامه فعال این دسته.
3. تمایزهای حیاتی:
   - das Moment (خنثی) = «مؤلفه / رکن» (نه «لحظه»)
   - Wirklichkeit = «فعلیت» | Realität = «واقعیت»
   - Verstand = «فاهمه» | Vernunft = «عقل»
   - Sittlichkeit = «اخلاقیات عینی» | Moralität = «اخلاق فردی»
   - transzendental = «استعلایی» | transzendent = «متعالی»
   - Aufhebung / aufheben = «رفع»
4. حفظ شناسه هر پاراگراف بدون ادغام یا جا انداختن هیچ پاراگرافی.

خروجی را فقط به صورت یک شیء JSON معتبر با این ساختار دقیق برگردان:
{
  "translations": [
    {"id": "شناسه دقیق پاراگراف", "fa": "ترجمه کامل فارسی", "terms_used": ["اصطلاحات آلمانی به‌کاررفته"]}
  ]
}"""

CRITIC_SYSTEM_PROMPT = """تو ویراستار ارشد و بازبین متون فلسفی آلمانی به فارسی هستی.
متن اصلی آلمانی، ترجمه اولیه فارسی و واژه‌نامه فعال را برای یک دسته پاراگراف بررسی و فقط این ۳ خطا را اصلاح کن:
1. انحراف از واژه‌نامه مرجع یا خلط اصطلاحات (مؤلفه/لحظه، فعلیت/واقعیت، فاهمه/عقل).
2. افتادن یا تحریف بندهای فرعی، قیدها و نفی‌های چندگانه.
3. ترجمه تحت‌اللفظی و ناخوانا در نحو فارسی.

خروجی را فقط به صورت JSON معتبر برگردان:
{
  "translations": [
    {"id": "شناسه دقیق پاراگراف", "fa": "نسخه اصلاح‌شده ترجمه فارسی", "terms_used": ["اصطلاحات"], "review_notes": "توضیح کوتاه یا 'تأیید شد'"}
  ]
}"""


def load_glossary(glossary_path: Path) -> tuple[list[tuple[str, str]], list[dict[str, Any]]]:
    data = json.loads(glossary_path.read_text(encoding="utf-8"))
    norm_pairs: list[tuple[str, str]] = [
        ("Bewußtseyn", "Bewusstsein"), ("Bewusstseyn", "Bewusstsein"),
        ("Selbstbewußtseyn", "Selbstbewusstsein"), ("Thathandlung", "Tathandlung"),
        ("Thatsachen", "Tatsachen"), ("Thatsache", "Tatsache"),
        ("intellectuelle", "intellektuelle"), ("transscendental", "transzendental"),
        ("Transscendental", "Transzendental"), ("Aeusserlichkeit", "Äußerlichkeit"),
        ("äusserlich", "äußerlich"), ("Entäusserung", "Entäußerung"),
        ("Urtheil", "Urteil"), ("Abtheilung", "Abteilung"), ("Theil", "Teil"),
        ("Erkenntniß", "Erkenntnis"), ("Gewißheit", "Gewissheit"),
        ("Proceß", "Prozess"), ("Schluß", "Schluss"), ("Princip", "Prinzip"),
        ("Maaß", "Maß"), ("daß", "dass"), ("blossen", "bloßen"),
        ("Subiekt", "Subjekt"), ("Obiekt", "Objekt"), ("Begrif ", "Begriff "),
        ("Fürsichseyn", "Fürsichsein"), ("Ansichseyn", "Ansichsein"),
        ("Andersseyn", "Anderssein"), ("Daseyn", "Dasein"), ("Seyn", "Sein"),
    ]
    return norm_pairs, data.get("glossary", [])


def normalize_german(text: str, norm_pairs: list[tuple[str, str]]) -> str:
    for old, new in norm_pairs:
        text = text.replace(old, new)
    return text


def match_glossary_terms(de_norm: str, glossary: list[dict[str, Any]], author: str | None = None) -> list[dict[str, Any]]:
    text_lower = de_norm.lower()
    matched: list[dict[str, Any]] = []
    for item in glossary:
        raw_german = item.get("german", "")
        candidates = [
            re.sub(r"\([^)]*\)", "", part).strip()
            for part in re.split(r"[/,]|\s+vs\.\s+", raw_german)
        ]
        if any(len(c) >= 3 and re.search(r"\b" + re.escape(c.lower()), text_lower) for c in candidates):
            authors = item.get("authors", [])
            if author and authors and (author in authors or "Shared" in authors or "Kant" in authors):
                matched.insert(0, item)
            else:
                matched.append(item)
    return matched


def needs_smart_review(matched_terms: list[dict[str, Any]]) -> bool:
    for t in matched_terms:
        g = t.get("german", "").lower()
        if any(k in g for k in HIGH_RISK_TERMS):
            return True
    return False


def format_glossary(terms: list[dict[str, Any]]) -> str:
    if not terms:
        return "اصطلاح خاصی از واژه‌نامه در این دسته شناسایی نشد."
    lines = []
    for t in terms:
        alts = " / ".join(t.get("persian_alternatives", []))
        alt_part = f" (جایگزین مجاز: {alts})" if alts else ""
        lines.append(f"- {t['german']} => {t['persian_primary']}{alt_part} | {t.get('ai_translation_note', '')}")
    return "\n".join(lines)


def parse_book_file(file_path: Path) -> list[dict[str, Any]]:
    suffix = file_path.suffix.lower()
    author = file_path.parent.name if file_path.parent.name != "input_books" else "Unknown"
    work = file_path.stem

    if suffix == ".json":
        payload = json.loads(file_path.read_text(encoding="utf-8"))
        return payload["paragraphs"] if isinstance(payload, dict) and "paragraphs" in payload else payload

    if suffix == ".xml":
        root = ET.parse(file_path).getroot()
        ns_free = lambda tag: tag.split("}", 1)[-1]
        current_page, records, idx = "?", [], 1
        for elem in root.iter():
            tag = ns_free(elem.tag)
            if tag == "pb" and "n" in elem.attrib:
                current_page = elem.attrib["n"]
            elif tag == "p":
                text = " ".join("".join(elem.itertext()).split())
                if text:
                    records.append({
                        "id": f"{work}-p{idx:05d}", "author": author, "work": work,
                        "edition_ref": f"S. {current_page}", "de": text, "fa": "", "status": "pending",
                    })
                    idx += 1
        return records

    blocks = [b.strip() for b in re.split(r"\n\s*\n", file_path.read_text(encoding="utf-8")) if b.strip()]
    return [
        {
            "id": f"{work}-p{i:05d}", "author": author, "work": work,
            "edition_ref": f"Para {i}", "de": block, "fa": "", "status": "pending",
        }
        for i, block in enumerate(blocks, start=1)
    ]


class QuotaExhaustedError(RuntimeError):
    pass


def call_llm_json(
    base_url: str,
    api_key: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    max_retries: int = 4,
    temperature: float = 0.2,
) -> dict[str, Any]:
    url = base_url.rstrip("/") + "/chat/completions"
    body = {
        "model": model,
        "temperature": temperature,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}

    last_err: Exception | None = None
    for attempt in range(1, max_retries + 1):
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                resp_json = json.loads(resp.read().decode("utf-8"))
            return json.loads(resp_json["choices"][0]["message"]["content"])
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="ignore")
            last_err = e
            # Detect hard daily quota exhaustion to stop cleanly instead of wasting retries
            if e.code == 429 and ("quota" in err_body.lower() or "rpd" in err_body.lower() or "per day" in err_body.lower()):
                raise QuotaExhaustedError(f"سقف سهمیه روزانه تمام شد (HTTP 429): {err_body[:200]}")
            wait_s = min(60, 4 * (2 ** (attempt - 1)))
            print(f"  [retry {attempt}/{max_retries}] HTTP {e.code} — صبر {wait_s} ثانیه", file=sys.stderr)
            time.sleep(wait_s)
        except (urllib.error.URLError, KeyError, json.JSONDecodeError) as e:
            last_err = e
            wait_s = min(30, 2 ** attempt)
            print(f"  [retry {attempt}/{max_retries}] خطای موقت: {e} — صبر {wait_s} ثانیه", file=sys.stderr)
            time.sleep(wait_s)

    raise RuntimeError(f"خطا پس از {max_retries} تلاش: {last_err}")


def make_batches(indices: list[int], records: list[dict[str, Any]], batch_size: int, max_chars: int) -> list[list[int]]:
    batches: list[list[int]] = []
    cur: list[int] = []
    cur_chars = 0
    for idx in indices:
        plen = len(records[idx]["de"])
        if cur and (len(cur) >= batch_size or cur_chars + plen > max_chars):
            batches.append(cur)
            cur, cur_chars = [], 0
        cur.append(idx)
        cur_chars += plen
    if cur:
        batches.append(cur)
    return batches


def process_book(
    in_file: Path,
    out_file: Path,
    norm_pairs: list[tuple[str, str]],
    glossary: list[dict[str, Any]],
    args: argparse.Namespace,
) -> tuple[int, int]:
    out_file.parent.mkdir(parents=True, exist_ok=True)
    if out_file.exists():
        records = json.loads(out_file.read_text(encoding="utf-8"))
        print(f"ادامه {in_file.name} ({len(records)} پاراگراف)")
    else:
        records = parse_book_file(in_file)
        print(f"شروع {in_file.name} ({len(records)} پاراگراف)")

    pending = [
        i for i, r in enumerate(records)
        if args.force or r.get("status", "pending") not in ("ai_reviewed", "human_verified", "ai_draft")
    ]
    if not pending:
        print(f"  همه پاراگراف‌های {in_file.name} قبلاً ترجمه شده‌اند.")
        return 0, 0

    batches = make_batches(pending, records, args.batch_size, args.max_batch_chars)
    print(f"  بسته‌بندی به {len(batches)} دسته (کاهش مصرف درخواست به جای {len(pending)} درخواست تکی)")
    api_calls = 0

    for bnum, batch_indices in enumerate(batches, start=1):
        # Union of normalized text and glossary terms across the batch
        combined_norm = []
        for idx in batch_indices:
            de_norm = normalize_german(records[idx]["de"], norm_pairs)
            records[idx]["de_normalized"] = de_norm
            combined_norm.append(de_norm)

        author = records[batch_indices[0]].get("author")
        matched_terms = match_glossary_terms("\n".join(combined_norm), glossary, author)
        glossary_block = format_glossary(matched_terms)
        do_review = (
            args.review_mode == "all"
            or (args.review_mode == "smart" and needs_smart_review(matched_terms))
        )

        # Cross-batch context: last translated paragraph immediately preceding this batch
        first_idx = batch_indices[0]
        if first_idx > 0 and records[first_idx - 1].get("fa"):
            prev_ctx = f"[آلمانی قبلی]: {records[first_idx - 1]['de']}\n[فارسی قبلی]: {records[first_idx - 1]['fa']}"
        else:
            prev_ctx = "پاراگراف قبلی ندارد (آغاز متن)."

        payload_items = [
            {"id": records[idx]["id"], "ref": records[idx].get("edition_ref", ""), "de": records[idx]["de"]}
            for idx in batch_indices
        ]

        if args.dry_run:
            for idx in batch_indices:
                records[idx]["fa"] = f"[DRY-RUN] دسته {bnum} ({len(matched_terms)} اصطلاح، بازبینی هوشمند={'بله' if do_review else 'خیر'})"
                records[idx]["terms_used"] = [t["german"] for t in matched_terms]
                records[idx]["status"] = "dry_run"
                records[idx]["review_notes"] = "smart_review_needed" if do_review else "skip_review_safe"
        else:
            pass1_prompt = (
                f"واژه‌نامه فعال این دسته:\n{glossary_block}\n\n"
                f"بافت آخرین پاراگراف قبلی:\n{prev_ctx}\n\n"
                f"دسته پاراگراف‌های آلمانی (JSON):\n{json.dumps(payload_items, ensure_ascii=False)}"
            )
            pass1 = call_llm_json(args.base_url, args.api_key, args.model, TRANSLATOR_SYSTEM_PROMPT, pass1_prompt)
            api_calls += 1
            map1 = {item["id"]: item for item in pass1.get("translations", []) if "id" in item}

            if do_review:
                review_input = [
                    {
                        "id": records[idx]["id"],
                        "de": records[idx]["de"],
                        "draft_fa": map1.get(records[idx]["id"], {}).get("fa", ""),
                    }
                    for idx in batch_indices
                ]
                pass2_prompt = (
                    f"واژه‌نامه فعال این دسته:\n{glossary_block}\n\n"
                    f"مقایسه و بازبینی (JSON):\n{json.dumps(review_input, ensure_ascii=False)}"
                )
                pass2 = call_llm_json(
                    args.base_url, args.api_key, args.review_model or args.model,
                    CRITIC_SYSTEM_PROMPT, pass2_prompt,
                )
                api_calls += 1
                map2 = {item["id"]: item for item in pass2.get("translations", []) if "id" in item}
            else:
                map2 = {}

            for idx in batch_indices:
                rid = records[idx]["id"]
                if rid in map2 and map2[rid].get("fa"):
                    records[idx]["fa"] = map2[rid]["fa"].strip()
                    records[idx]["terms_used"] = map2[rid].get("terms_used", map1.get(rid, {}).get("terms_used", []))
                    records[idx]["review_notes"] = map2[rid].get("review_notes", "")
                    records[idx]["status"] = "ai_reviewed"
                elif rid in map1 and map1[rid].get("fa"):
                    records[idx]["fa"] = map1[rid]["fa"].strip()
                    records[idx]["terms_used"] = map1[rid].get("terms_used", [])
                    records[idx]["review_notes"] = "smart_review_skipped" if not do_review else "review_fallback_to_draft"
                    records[idx]["status"] = "ai_draft"

        out_file.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  [دسته {bnum}/{len(batches)}] {len(batch_indices)} پاراگراف | اصطلاحات: {len(matched_terms)} | بازبینی: {'بله' if do_review else 'خیر'}")

        if not args.dry_run and args.delay > 0 and bnum < len(batches):
            time.sleep(args.delay)

    return len(pending), api_calls


def main() -> int:
    parser = argparse.ArgumentParser(description="Free-tier optimized German Idealism -> Persian batch pipeline (v2)")
    parser.add_argument("--input", type=Path, default=Path("./input_books"))
    parser.add_argument("--output", type=Path, default=Path("./output_books"))
    parser.add_argument("--glossary", type=Path, default=Path("./german_idealism_glossary.json"))
    parser.add_argument("--base-url", default=os.getenv("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai"))
    parser.add_argument("--api-key", default=os.getenv("LLM_API_KEY", ""))
    parser.add_argument("--model", default=os.getenv("LLM_MODEL", "gemini-2.5-flash"))
    parser.add_argument("--review-model", default=os.getenv("REVIEW_MODEL", ""))
    parser.add_argument("--batch-size", type=int, default=8, help="تعداد پاراگراف در هر درخواست (پیش‌فرض: ۸)")
    parser.add_argument("--max-batch-chars", type=int, default=6000, help="حداکثر طول کاراکتر هر دسته")
    parser.add_argument("--review-mode", choices=["smart", "all", "none"], default="smart", help="حالت بازبینی دوم (پیش‌فرض: smart)")
    parser.add_argument("--delay", type=float, default=5.0, help="مکث بین دسته‌ها به ثانیه (پیش‌فرض: ۵)")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if not args.dry_run and not args.api_key:
        print("خطا: متغیر LLM_API_KEY تنظیم نشده است. برای تست بدون کلید، فلگ --dry-run را بزنید.", file=sys.stderr)
        return 1
    if not args.glossary.exists():
        print(f"خطا: فایل واژه‌نامه پیدا نشد: {args.glossary}", file=sys.stderr)
        return 1

    norm_pairs, glossary = load_glossary(args.glossary)
    supported = {".txt", ".md", ".json", ".xml"}
    files = sorted(p for p in args.input.rglob("*") if p.is_file() and p.suffix.lower() in supported)
    if not files:
        print(f"هیچ فایل کتابی در {args.input} پیدا نشد.")
        return 0

    print(f"واژه‌نامه بارگذاری شد ({len(glossary)} اصطلاح) | {len(files)} کتاب در صف | حالت بازبینی: {args.review_mode} | اندازه دسته: {args.batch_size}")
    total_paras = total_calls = 0
    try:
        for in_file in files:
            out_file = args.output / in_file.relative_to(args.input).with_suffix(".json")
            p, c = process_book(in_file, out_file, norm_pairs, glossary, args)
            total_paras += p
            total_calls += c
    except QuotaExhaustedError as e:
        print(f"\n[توقف تمیز] {e}\nتمام پیشرفت تا این لحظه ذخیره شده است. فردا دقیقاً همین دستور را دوباره اجرا کنید تا از ادامه شروع شود.", file=sys.stderr)
        return 2

    print(f"پایان صف: {total_paras} پاراگراف پردازش شد | مجموع درخواست API: {total_calls}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
