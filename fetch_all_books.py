import re
import urllib.request
from pathlib import Path
from urllib.parse import urljoin

AUTHORS = {
    "Hegel": "hegel.idealismedition.com",
    "Fichte": "fichte.idealismedition.com",
    "Schelling": "schelling.idealismedition.com",
    "Jacobi": "jacobi.idealismedition.com",
    "Reinhold": "reinhold.idealismedition.com",
    "Maimon": "maimon.idealismedition.com",
    "Schulze": "schulze.idealismedition.com",
}

def fetch_text(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=45) as resp:
        return resp.read().decode("utf-8", errors="ignore")

def download_file(url: str, dest: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=90) as resp:
        dest.write_bytes(resp.read())

for author, host in AUTHORS.items():
    base_url = f"https://{host}/"
    out_dir = Path("input_books") / author
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        html = fetch_text(base_url)
    except Exception as e:
        print(f"[skip] {author}: {e}")
        continue

    links = sorted(set(re.findall(r'href=["\']([^"\']+\.xml)["\']', html, re.I)))
    print(f"{author}: {len(links)} فایل XML پیدا شد")
    for href in links:
        full_url = urljoin(base_url, href)
        dest = out_dir / Path(href.split("?")[0]).name
        if dest.exists() and dest.stat().st_size > 0:
            continue
        try:
            download_file(full_url, dest)
            print(f"  [ok] {dest}")
        except Exception as e:
            print(f"  [err] {full_url}: {e}")
          
