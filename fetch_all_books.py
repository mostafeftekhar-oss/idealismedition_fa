#!/usr/bin/env python3
"""دانلود خودکار همه فایل‌های TEI-XML از idealismedition.com (بدون هیچ وابستگی خارجی)."""
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE_DIR = Path("input_books")
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; idealismedition_fa/1.0)"}

SUBDOMAINS = {
    "Hegel": "https://hegel.idealismedition.com/",
    "Fichte": "https://fichte.idealismedition.com/",
    "Schelling": "https://schelling.idealismedition.com/",
    "Reinhold": "https://reinhold.idealismedition.com/",
    "Maimon": "https://maimon.idealismedition.com/",
    "Schulze": "https://schulze.idealismedition.com/",
    "Jacobi": "https://jacobi.idealismedition.com/",
}

DIRECT_URLS = {
    "Fichte": (
        [f"https://fichte.idealismedition.com/assets/dtabf/FSW{i}.xml" for i in range(1, 9)]
        + [f"https://fichte.idealismedition.com/assets/dtabf/FNW{i}.xml" for i in range(1, 4)]
    ),
    "Schelling": (
        [f"https://schelling.idealismedition.com/assets/dtabf/SWI{i:02d}.xml" for i in range(1, 11)]
        + [f"https://schelling.idealismedition.com/assets/dtabf/SWII{i:02d}.xml" for i in range(1, 5)]
    ),
    "Jacobi": (
        [f"https://jacobi.idealismedition.com/assets/dtabf/JW{i}.xml" for i in range(1, 7)]
        + [f"https://jacobi.idealismedition.com/assets/dtabf/JW{i:02d}.xml" for i in range(1, 7)]
        + [
            "https://jacobi.idealismedition.com/assets/dtabf/JW4_1.xml",
            "https://jacobi.idealismedition.com/assets/dtabf/JW4_2.xml",
            "https://jacobi.idealismedition.com/assets/dtabf/JW4_3.xml",
        ]
    ),
}


def fetch_bytes(url: str, timeout: int = 30) -> bytes:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def discover_xml_links(base_url: str) -> list[str]:
    try:
        html = fetch_bytes(base_url, timeout=20).decode("utf-8", errors="ignore")
    except Exception as e:
        print(f"  [هشدار] دسترسی به {base_url} انجام نشد: {e}")
        return []
    matches = re.findall(r'href=["\']([^"\']+\.xml)["\']', html, flags=re.I)
    urls = []
    seen = set()
    for m in matches:
        full = urllib.parse.urljoin(base_url, m)
        if full not in seen:
            seen.add(full)
            urls.append(full)
    return urls


def download_if_missing(author: str, url: str) -> str:
    author_dir = BASE_DIR / author
    author_dir.mkdir(parents=True, exist_ok=True)
    fname = Path(urllib.parse.urlparse(url).path).name
    if not fname.lower().endswith(".xml"):
        return "skip"
    dest = author_dir / fname
    if dest.exists() and dest.stat().st_size > 100:
        return "exists"
    try:
        data = fetch_bytes(url, timeout=45)
        if b"<" not in data[:200]:
            return "invalid"
        dest.write_bytes(data)
        print(f"  [+] دانلود شد: {author}/{fname} ({len(data)//1024} KB)")
        return "downloaded"
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return "missing"
        print(f"  [!] خطای HTTP {e.code} برای {url}")
        return "error"
    except Exception as e:
        print(f"  [!] خطا برای {url}: {e}")
        return "error"


def main() -> None:
    total_new = 0
    total_existing = 0

    for author, base_url in SUBDOMAINS.items():
        candidates = list(DIRECT_URLS.get(author, []))
        for link in discover_xml_links(base_url):
            if link not in candidates:
                candidates.append(link)

        new_count = 0
        exist_count = 0
        for url in candidates:
            status = download_if_missing(author, url)
            if status == "downloaded":
                new_count += 1
            elif status == "exists":
                exist_count += 1

        total_new += new_count
        total_existing += exist_count
        print(f"[{author}] جدید: {new_count} | از قبل موجود: {exist_count}")

    print(f"پایان بررسی — دانلود جدید: {total_new} | مجموع فایل‌های موجود: {total_new + total_existing}")


if __name__ == "__main__":
    main()
