"""Tải phần dữ liệu kỹ năng cần cho ba vị trí từ ESCO, O*NET OnLine và roadmap.sh.

Chỉ script này cần mạng. Kết quả lưu nhỏ gọn vào data/raw/skills/<nguồn>/, mỗi file
ghi kèm URL đã gọi và ngày truy cập. data/raw/ không sửa sau khi lưu, nên script
không ghi đè file đã có (muốn tải lại thì tự xóa file cũ và ghi lý do).

    python scripts/fetch_skill_sources.py              # tải mọi nguồn còn thiếu
    python scripts/fetch_skill_sources.py --only esco  # chỉ một nguồn

Nguồn và giấy phép:
- ESCO API (Ủy ban châu Âu), https://ec.europa.eu/esco/api — được tái sử dụng có ghi nguồn
  (Quyết định 2011/833/EU).
- O*NET OnLine (Bộ Lao động Hoa Kỳ), https://www.onetonline.org — CC BY 4.0.
- roadmap.sh, https://roadmap.sh — giấy phép chỉ cho dùng cá nhân, cấm đăng lại nội dung.
  File tải về chỉ để trên máy (đã đưa vào .gitignore), chỉ dùng tên chủ đề và quan hệ
  cha–con để tham khảo thứ tự tiên quyết.

Vị trí và nghề tương ứng khai báo trong POSITIONS dưới đây (chỉ dùng cho script này,
không đưa vào career_rag/ theo ADR 0001 mục 6).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import re
import ssl
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_SKILLS_DIR = PROJECT_ROOT / "data" / "raw" / "skills"

ESCO_API = "https://ec.europa.eu/esco/api"
ONET_BASE = "https://www.onetonline.org"
ROADMAP_BASE = "https://roadmap.sh"
USER_AGENT = "Mozilla/5.0 (compatible; kltn-skill-taxonomy/0.1; academic research script)"
DELAY_SECONDS = 0.3

# Ánh xạ vị trí -> nghề trong từng nguồn. Tên nghề ESCO được đối chiếu với kết quả
# tìm kiếm thật; nếu API không trả về đúng tên này thì script báo lỗi, không đoán.
POSITIONS = {
    "backend": {
        "esco_query": "software developer",
        "esco_title": "software developer",
        "onet_code": "15-1252.00",
        "roadmap": "backend",
    },
    "data_analyst": {
        "esco_query": "data analyst",
        "esco_title": "data analyst",
        "onet_code": "15-2051.01",
        "roadmap": "data-analyst",
    },
    "digital_mkt": {
        "esco_query": "digital marketing",
        "esco_title": "online marketer",
        "onet_code": "13-1161.01",
        "roadmap": None,  # roadmap.sh không có lộ trình Digital Marketing
    },
}

ONET_TABLES = {
    "technology": "tc/{code}/Software_Skills_{dash}.csv?fmt=csv&s=s",
    "essential_skills": "sb/{code}/Essential_Skills_{dash}.csv?fmt=csv&s=IM&t=-10",
    "knowledge": "kn/{code}/Knowledge_{dash}.csv?fmt=csv&s=IM&t=-10",
}

ROADMAP_NODE_TYPES = {"topic", "subtopic"}


def _ssl_context() -> ssl.SSLContext:
    """Dùng bộ chứng chỉ của certifi nếu có (Python trên macOS hay thiếu CA hệ thống).

    certifi đã có sẵn trong .venv do requests kéo theo; không thêm vào requirements.txt.
    Vẫn kiểm tra chứng chỉ đầy đủ, chỉ đổi nơi lấy danh sách CA.
    """
    try:
        import certifi
    except ImportError:
        return ssl.create_default_context()
    return ssl.create_default_context(cafile=certifi.where())


SSL_CONTEXT = _ssl_context()


def http_get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60, context=SSL_CONTEXT) as response:
        data = response.read()
    time.sleep(DELAY_SECONDS)
    return data


def get_json(url: str) -> dict:
    return json.loads(http_get(url).decode("utf-8"))


def write_new(path: Path, payload: dict) -> None:
    """Ghi file mới; từ chối ghi đè để giữ nguyên tắc data/raw không sửa."""
    if path.exists():
        raise FileExistsError(f"{path} đã có; data/raw không ghi đè.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def fetch_esco(position: str, spec: dict, accessed: str) -> dict:
    query = urllib.parse.urlencode(
        {"text": spec["esco_query"], "type": "occupation", "language": "en", "limit": 10}
    )
    search_url = f"{ESCO_API}/search?{query}"
    results = get_json(search_url)["_embedded"]["results"]
    matches = [r for r in results if r["title"].strip().lower() == spec["esco_title"]]
    if not matches:
        titles = [r["title"] for r in results]
        raise RuntimeError(f"ESCO không trả về nghề '{spec['esco_title']}'; nhận được {titles}")
    occupation_uri = matches[0]["uri"]
    occupation_url = f"{ESCO_API}/resource/occupation?" + urllib.parse.urlencode(
        {"uri": occupation_uri, "language": "en"}
    )
    occupation = get_json(occupation_url)
    skills = []
    for relation, key in (("essential", "hasEssentialSkill"), ("optional", "hasOptionalSkill")):
        for link in occupation["_links"].get(key, []):
            detail = get_json(link["href"])
            alt = (detail.get("alternativeLabel") or {}).get("en", [])
            reuse = [r.get("title", "") for r in detail["_links"].get("hasReuseLevel", [])]
            description = ((detail.get("description") or {}).get("en") or {}).get("literal", "")
            skills.append({
                "uri": link["uri"],
                "title": link["title"],
                "relation": relation,
                "skill_type": link.get("skillType", "").rsplit("/", 1)[-1],
                "reuse_level": ";".join(reuse),
                "alt_labels": alt,
                "description": description,
                "url": link["href"],
            })
    return {
        "source": "ESCO",
        "position": position,
        "accessed": accessed,
        "search_url": search_url,
        "search_results": [{"title": r["title"], "uri": r["uri"]} for r in results],
        "occupation": {
            "uri": occupation_uri,
            "title": occupation.get("title", ""),
            "code": occupation.get("code", ""),
            "url": occupation_url,
        },
        "skills": skills,
    }


def parse_onet_flags(html: str, code: str) -> dict[str, list[str]]:
    """Lấy cờ Hot Technology / In Demand của từng ví dụ công nghệ trên trang chi tiết."""
    flags: dict[str, set[str]] = {}
    pattern = re.compile(
        r'href="/search/tech/example\?e=([^"&]+)&amp;j=' + re.escape(code) + r'"[^>]*title="([^"]+)"'
    )
    for encoded, title in pattern.findall(html):
        name = urllib.parse.unquote(encoded).replace("+", " ")
        flags.setdefault(name, set()).add(title)
    return {name: sorted(values) for name, values in sorted(flags.items())}


def fetch_onet(position: str, spec: dict, accessed: str) -> dict:
    code = spec["onet_code"]
    dash = code.replace(".", "-")
    details_url = f"{ONET_BASE}/link/details/{code}"
    html = http_get(details_url).decode("utf-8")
    title_match = re.search(r"<title>([^<]+)</title>", html)
    tables = {}
    for name, template in ONET_TABLES.items():
        url = f"{ONET_BASE}/link/table/details/" + template.format(code=code, dash=dash)
        text = http_get(url).decode("utf-8-sig")
        tables[name] = {"url": url, "rows": list(csv.DictReader(io.StringIO(text)))}
    return {
        "source": "O*NET OnLine",
        "license": "CC BY 4.0",
        "position": position,
        "accessed": accessed,
        "occupation": {
            "code": code,
            "title": title_match.group(1).strip() if title_match else "",
            "url": details_url,
        },
        "technology_flags": parse_onet_flags(html, code),
        "tables": tables,
    }


def fetch_roadmap(position: str, spec: dict, accessed: str) -> dict:
    slug = spec["roadmap"]
    json_url = f"{ROADMAP_BASE}/{slug}.json"
    data = get_json(json_url)
    nodes = [
        {
            "id": n["id"],
            "type": n["type"],
            "label": (n.get("data") or {}).get("label", ""),
            "x": round(n.get("position", {}).get("x", 0)),
            "y": round(n.get("position", {}).get("y", 0)),
        }
        for n in data.get("nodes", [])
        if n.get("type") in ROADMAP_NODE_TYPES
    ]
    kept = {n["id"] for n in nodes}
    edges = [
        {"source": e["source"], "target": e["target"]}
        for e in data.get("edges", [])
        if e.get("source") in kept and e.get("target") in kept
    ]
    return {
        "source": "roadmap.sh",
        "position": position,
        "accessed": accessed,
        "page_url": f"{ROADMAP_BASE}/{slug}",
        "json_url": json_url,
        "title": data.get("title", ""),
        "nodes": nodes,
        "edges": edges,
    }


def fetch_roadmap_links(position: str, spec: dict, accessed: str) -> dict:
    """Nút 'button' trên lộ trình trỏ sang một lộ trình roadmap.sh khác (Docker, SQL, Python...).

    Lần tải đầu (file <vị trí>.json) chỉ lấy topic/subtopic nên sót các nút này; vì
    data/raw không ghi đè, phần bổ sung lưu thành file riêng <vị trí>_links.json.
    Bỏ nút trỏ về trang chủ, trang dự án mẫu và bản rút gọn của chính lộ trình.
    """
    slug = spec["roadmap"]
    json_url = f"{ROADMAP_BASE}/{slug}.json"
    data = get_json(json_url)
    nodes = []
    for n in data.get("nodes", []):
        info = n.get("data") or {}
        href = (info.get("href") or "").strip()
        if n.get("type") != "button" or not href.startswith(ROADMAP_BASE + "/"):
            continue
        if "/projects" in href or href.rstrip("/") == ROADMAP_BASE:
            continue
        nodes.append({
            "id": n["id"],
            "type": "button",
            "label": info.get("label", ""),
            "href": href,
            "x": round(n.get("position", {}).get("x", 0)),
            "y": round(n.get("position", {}).get("y", 0)),
        })
    return {
        "source": "roadmap.sh",
        "position": position,
        "accessed": accessed,
        "page_url": f"{ROADMAP_BASE}/{slug}",
        "json_url": json_url,
        "title": data.get("title", ""),
        "nodes": nodes,
        "edges": [],
    }


# tên -> (hàm tải, thư mục trong data/raw/skills, mẫu tên file)
FETCHERS = {
    "esco": (fetch_esco, "esco", "{position}.json"),
    "onet": (fetch_onet, "onet", "{position}.json"),
    "roadmap_sh": (fetch_roadmap, "roadmap_sh", "{position}.json"),
    "roadmap_sh_links": (fetch_roadmap_links, "roadmap_sh", "{position}_links.json"),
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Tải dữ liệu kỹ năng từ ESCO, O*NET, roadmap.sh.")
    parser.add_argument("--only", choices=sorted(FETCHERS))
    args = parser.parse_args(argv)
    accessed = dt.date.today().isoformat()
    failures = []
    for source, (fetch, folder, filename) in FETCHERS.items():
        if args.only and source != args.only:
            continue
        for position, spec in POSITIONS.items():
            if folder == "roadmap_sh" and not spec["roadmap"]:
                print(f"[bỏ qua] {source}/{position}: nguồn không có lộ trình cho vị trí này")
                continue
            path = RAW_SKILLS_DIR / folder / filename.format(position=position)
            if path.exists():
                print(f"[đã có] {path.relative_to(PROJECT_ROOT)}")
                continue
            try:
                payload = fetch(position, spec, accessed)
            except Exception as exc:  # ghi rõ lỗi, không thay bằng dữ liệu tự nghĩ ra
                failures.append(f"{source}/{position}: {type(exc).__name__}: {exc}")
                print(f"[lỗi] {failures[-1]}", file=sys.stderr)
                continue
            write_new(path, payload)
            print(f"[đã lưu] {path.relative_to(PROJECT_ROOT)}")
    if failures:
        print("\nNguồn không truy cập được:\n- " + "\n- ".join(failures), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
