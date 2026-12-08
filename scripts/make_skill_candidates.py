"""Sinh danh sách ỨNG VIÊN kỹ năng từ dữ liệu nguồn đã tải trong data/raw/skills/.

Chạy offline, sinh lại được:

    python scripts/make_skill_candidates.py        # hoặc: python -m scripts.make_skill_candidates

Kết quả: data/gold/skills/candidates_review.csv. Script chỉ ghi các cột máy sinh; cột
keep và note của sinh viên được giữ nguyên qua các lần chạy lại (khóa: position +
canonical_proposed). Script KHÔNG điền keep: quyết định giữ kỹ năng nào là của sinh viên,
vì canonical trong danh mục là nền của nhãn vàng.

Quy tắc lấy ứng viên (áp dụng như nhau cho mọi vị trí, chỉ dựa trên tín hiệu của nguồn):

- ESCO: mọi kỹ năng essential và optional của nghề tương ứng.
- O*NET: ví dụ công nghệ được O*NET gắn cờ Hot Technology hoặc In Demand; kỹ năng
  (Skills) và kiến thức (Knowledge) có Importance >= 50.
- roadmap.sh: nút topic và subtopic (<vị trí>.json) và nút button trỏ sang một lộ trình
  roadmap.sh khác (<vị trí>_links.json, ví dụ Docker, SQL, Python); bỏ nút dạng câu hỏi
  (kết thúc bằng '?') và vài nút tiêu đề mục trong ROADMAP_HEADERS. Tiên quyết đề xuất chỉ lấy từ cạnh topic -> subtopic
  có thật trong dữ liệu (subtopic cần topic cha); cạnh topic -> topic không coi là tiên quyết.

Gộp trùng giữa các nguồn: so tên đã chuẩn hóa (bỏ phần chú giải trong ngoặc của ESCO,
không phân biệt hoa thường) và bảng SAME_AS dưới đây. Mọi đề xuất của script
(SAME_AS, RENAMES, ALIAS_SUGGESTIONS, phân nhóm) chỉ là gợi ý để sinh viên duyệt;
tên gốc của nguồn luôn ghi ở cột source_labels.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.skill_taxonomy_common import (  # noqa: E402
    RAW_SKILLS_DIR,
    REVIEW_COLUMNS,
    REVIEW_HUMAN_COLUMNS,
    REVIEW_PATH,
    join_multi,
)

ONET_MIN_IMPORTANCE = 50
SOURCES = ("esco", "onet", "roadmap_sh")
SOURCE_NAMES = {"esco": "ESCO", "onet": "O*NET", "roadmap_sh": "roadmap.sh"}

ROADMAP_HEADERS = {
    "introduction",
    "frontend basics",
    "pick a backend language",
    "learn the basics",
    "learn a language",
    "applications",
}

# Tên nguồn (chữ thường, đã bỏ ngoặc) -> tên chuẩn đề xuất, để gộp các cách gọi của cùng
# một công cụ giữa các nguồn. Chỉ gộp khi chắc chắn là cùng một thứ.
SAME_AS = {
    "oracle java": "Java",
    "structured query language sql": "SQL",
    "cascading style sheets css": "CSS",
    "microsoft excel": "Excel",
    "microsoft power bi": "Power BI",
    "the mathworks matlab": "MATLAB",
    "sas language": "SAS",
    "kafka": "Apache Kafka",
    "spark": "Apache Spark",
    "pytorch": "PyTorch",
    "tensorflow": "TensorFlow",
    "ansible software": "Ansible",
    "jenkins ci": "Jenkins",
    "dynamodb": "Amazon DynamoDB",
    "ms sql": "Microsoft SQL Server",
    "microsoft asp.net": "ASP.NET",
    "atlassian jira": "Jira",
    "atlassian confluence": "Confluence",
    "atlassian bitbucket": "Bitbucket",
    "ibm terraform": "Terraform",
    "google looker analytics": "Looker",
    "salesforce software": "Salesforce",
    "hubspot software": "HubSpot",
    "sap software": "SAP",
    "alteryx software": "Alteryx",
    "informatica software": "Informatica",
    "workday software": "Workday",
    "esri arcgis software": "ArcGIS",
    "microsoft office software": "Microsoft Office",
    "marketo marketing automation": "Marketo",
    "learn sql": "SQL",
    "ml roadmap": "Machine Learning",
}

# Đổi nhãn dạng động từ dài của ESCO thành tên ngắn hay gặp trong JD. Tên gốc vẫn ở source_labels.
RENAMES = {
    "conduct search engine optimisation": "SEO",
    "execute email marketing": "Email marketing",
    "apply social media marketing": "Social media marketing",
    "conduct mobile marketing": "Mobile marketing",
    "perform copywriting": "Copywriting",
    "content marketing strategy": "Content marketing",
    "perform market research": "Market research",
    "perform data cleansing": "Data cleaning",
    "use object-oriented programming": "Object-oriented programming",
    "use software design patterns": "Design patterns",
    "debug software": "Debugging",
}

# Nhãn trùng chữ nhưng khác nghĩa giữa nguồn: đổi tên theo (nguồn, loại) để không gộp nhầm.
KIND_RENAMES = {
    ("onet_skill", "monitoring"): "Monitoring (work performance)",
}

# Cách viết phổ biến đề xuất thêm (không phải nguồn chính thức; sinh viên duyệt).
ALIAS_SUGGESTIONS = {
    "JavaScript": ["JS"],
    "TypeScript": ["TS"],
    "PostgreSQL": ["Postgres", "psql"],
    "Python": ["Python 3", "Python3"],
    "C#": ["C Sharp", "CSharp"],
    "Go": ["Golang"],
    "Microsoft SQL Server": ["MSSQL", "MS SQL", "SQL Server"],
    "Transact-SQL": ["T-SQL"],
    "Oracle PL/SQL": ["PL/SQL"],
    "Excel": ["Microsoft Excel", "MS Excel"],
    "Power BI": ["Microsoft Power BI", "PowerBI"],
    "Google Analytics": ["GA", "GA4", "Google Analytics 4"],
    "Google Ads": ["Google AdWords", "quảng cáo Google"],
    "Google Tag Manager": ["GTM"],
    "Facebook": ["Facebook Ads", "Meta Ads", "quảng cáo Facebook", "chạy quảng cáo Facebook"],
    "SEO": ["search engine optimisation", "search engine optimization", "tối ưu hóa công cụ tìm kiếm"],
    "Social media marketing": ["SMM", "marketing mạng xã hội"],
    "Copywriting": ["viết content", "copywriter"],
    "Market research": ["nghiên cứu thị trường"],
    "Data cleaning": ["data cleansing", "làm sạch dữ liệu"],
    "Object-oriented programming": ["OOP", "lập trình hướng đối tượng"],
    "Design patterns": ["software design patterns"],
    "Apache Kafka": ["Kafka"],
    "Apache Spark": ["Spark", "PySpark"],
    "Amazon DynamoDB": ["DynamoDB"],
    "Jira": ["JIRA", "Atlassian JIRA"],
    "Jenkins": ["Jenkins CI"],
    "Vue.js": ["Vue", "VueJS"],
    "React": ["ReactJS", "React.js"],
    "Node.js": ["NodeJS", "Node"],
    "REST": ["RESTful API", "REST API"],
    "CI / CD": ["CI/CD"],
    "Unit Testing": ["unit test"],
    "English Language": ["tiếng Anh", "English"],
    "Tableau": ["Tableau Desktop"],
}

LANGUAGES = {
    "python", "java", "javascript", "typescript", "php", "go", "rust", "c#", "ruby", "scala",
    "r", "perl", "swift", "kotlin", "c++", "objective-c", "erlang", "haskell", "groovy",
    "coffeescript", "cobol", "pascal", "lisp", "common lisp", "prolog", "apl", "assembly",
    "smalltalk", "ml", "abap", "vbscript", "openedge advanced business language", "scratch",
    "sql", "transact-sql", "oracle pl/sql", "html", "css", "bash", "unix shell",
    "microsoft powershell", "xquery", "sparql", "n1ql", "mdx", "linq", "sas",
    "resource description framework query language", "extensible markup language xml",
}
FRAMEWORKS = {
    "spring boot", "spring framework", "django", "react", "vue.js", "bootstrap", "jquery",
    "asp.net", "hibernate orm", "apache spark", "tensorflow", "pytorch", "pandas", "matplotlib",
    "seaborn", "ggplot2", "dplyr", "junit", "selenium", "hadoop", "oracle java 2 platform enterprise edition j2ee",
}


@dataclass
class SourceItem:
    position: str
    label: str
    source: str
    kind: str
    url: str
    accessed: str
    signal: str
    alt_labels: list[str] = field(default_factory=list)
    parent_label: str = ""
    reuse_level: str = ""


@dataclass
class Candidate:
    position: str
    canonical: str
    items: list[SourceItem] = field(default_factory=list)
    parents: list[str] = field(default_factory=list)
    category: str = ""


def strip_note(label: str) -> str:
    """Bỏ phần chú giải trong ngoặc ở cuối nhãn ESCO, ví dụ 'Python (computer programming)'."""
    return re.sub(r"\s*\([^)]*\)\s*$", "", label).strip()


def canonical_name(item: SourceItem) -> str:
    label = item.label.strip()
    base = strip_note(label) if item.source == "esco" else label
    key = base.casefold()
    if (item.kind, key) in KIND_RENAMES:
        return KIND_RENAMES[(item.kind, key)]
    if key in RENAMES:
        return RENAMES[key]
    if key in SAME_AS:
        return SAME_AS[key]
    return base


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def items_from_esco(data: dict) -> list[SourceItem]:
    return [
        SourceItem(
            position=data["position"],
            label=s["title"],
            source="esco",
            kind=f"esco_{s['skill_type']}",
            url=s["url"],
            accessed=data["accessed"],
            signal=f"ESCO {s['relation']} {s['skill_type']} ({data['occupation']['title']})",
            alt_labels=list(s.get("alt_labels", [])),
            reuse_level=s.get("reuse_level", ""),
        )
        for s in data["skills"]
    ]


def items_from_onet(data: dict) -> list[SourceItem]:
    occupation = data["occupation"]
    common = {"position": data["position"], "source": "onet", "url": occupation["url"],
              "accessed": data["accessed"]}
    items = []
    flags = data["technology_flags"]
    for row in data["tables"]["technology"]["rows"]:
        name = row["Example"]
        if name in flags:
            items.append(SourceItem(label=name, kind="onet_tech", **common,
                                    signal=f"O*NET {'/'.join(flags[name])} — {row['Category']}"))
    for table, column, kind in (("essential_skills", "Essential Skill", "onet_skill"),
                                ("knowledge", "Knowledge", "onet_knowledge")):
        for row in data["tables"][table]["rows"]:
            importance = int(row["Importance"])
            if importance >= ONET_MIN_IMPORTANCE:
                label = "O*NET skill" if kind == "onet_skill" else "O*NET knowledge"
                items.append(SourceItem(label=row[column], kind=kind, **common,
                                        signal=f"{label}, importance {importance}"))
    return items


def items_from_roadmap(data: dict) -> list[SourceItem]:
    nodes = {n["id"]: n for n in data["nodes"]}
    parent_of: dict[str, list[str]] = {}
    for edge in data["edges"]:
        source, target = nodes.get(edge["source"]), nodes.get(edge["target"])
        if source and target and source["type"] == "topic" and target["type"] == "subtopic":
            parent_of.setdefault(target["id"], []).append(source["label"])
    items = []
    for node in sorted(data["nodes"], key=lambda n: (n["y"], n["x"])):
        label = node["label"].strip()
        if not label or label.endswith("?") or label.casefold() in ROADMAP_HEADERS:
            continue
        parents = [p for p in parent_of.get(node["id"], []) if p.casefold() not in ROADMAP_HEADERS]
        items.append(SourceItem(
            position=data["position"], label=label, source="roadmap_sh", kind="roadmap",
            url=data["page_url"], accessed=data["accessed"],
            signal=(f"roadmap.sh button -> {node['href']}" if node.get("href") else f"roadmap.sh {node['type']}"),
            parent_label=parents[0] if parents else "",
        ))
    return items


LOADERS = {"esco": items_from_esco, "onet": items_from_onet, "roadmap_sh": items_from_roadmap}


def load_items(raw_dir: Path = RAW_SKILLS_DIR) -> list[SourceItem]:
    items: list[SourceItem] = []
    for source in SOURCES:
        for path in sorted((raw_dir / source).glob("*.json")):
            items.extend(LOADERS[source](load_json(path)))
    return items


def propose_category(items: list[SourceItem], canonical: str) -> str:
    """Đề xuất nhóm từ tín hiệu nguồn; gọi trên mọi mục cùng tên ở MỌI vị trí để nhất quán."""
    names = {canonical.casefold()} | {strip_note(i.label).casefold() for i in items}
    kinds = {i.kind for i in items}
    if names & LANGUAGES:
        return "ngon_ngu_lap_trinh"
    if names & FRAMEWORKS:
        return "framework"
    if "english language" in names:
        return "ngoai_ngu"
    if "onet_tech" in kinds:
        return "cong_cu"
    if "onet_knowledge" in kinds:
        return "kien_thuc"
    if "onet_skill" in kinds:
        return "ky_nang_mem"
    if any(i.source == "esco" and i.reuse_level.startswith("transversal") for i in items):
        return "ky_nang_mem"
    if "esco_skill" in kinds:
        return "ky_thuat"
    return "kien_thuc"


def build_candidates(items: list[SourceItem]) -> list[Candidate]:
    merged: dict[tuple[str, str], Candidate] = {}
    for item in items:
        name = canonical_name(item)
        key = (item.position, name.casefold())
        candidate = merged.setdefault(key, Candidate(item.position, name))
        candidate.items.append(item)
    # Tiên quyết: topic cha trên roadmap.sh, chỉ khi cha cũng là ứng viên cùng vị trí.
    for candidate in merged.values():
        for item in candidate.items:
            if not item.parent_label:
                continue
            parent_item = SourceItem(candidate.position, item.parent_label, "roadmap_sh", "roadmap", "", "", "")
            parent_key = (candidate.position, canonical_name(parent_item).casefold())
            parent = merged.get(parent_key)
            if parent and parent is not candidate and parent.canonical not in candidate.parents:
                candidate.parents.append(parent.canonical)
    # Gom mục cùng tên ở mọi vị trí để nhóm đề xuất giống nhau (build báo lỗi nếu lệch).
    pooled: dict[str, list[SourceItem]] = {}
    for candidate in merged.values():
        pooled.setdefault(candidate.canonical.casefold(), []).extend(candidate.items)
    for candidate in merged.values():
        candidate.category = propose_category(pooled[candidate.canonical.casefold()], candidate.canonical)
    return sorted(merged.values(), key=lambda c: (c.position, c.canonical.casefold()))


def candidate_row(candidate: Candidate) -> dict[str, str]:
    items = candidate.items
    alt_labels = [a for i in items for a in i.alt_labels]
    suggestions = [a for a in ALIAS_SUGGESTIONS.get(candidate.canonical, []) if a != candidate.canonical]
    return {
        "position": candidate.position,
        "canonical_proposed": candidate.canonical,
        "aliases_proposed": join_multi(suggestions),
        "category": candidate.category,
        "prerequisites": join_multi(candidate.parents),
        "source": join_multi(SOURCE_NAMES[i.source] for i in items),
        "source_labels": join_multi(i.label for i in items),
        "source_url": join_multi(i.url for i in items),
        "accessed": join_multi(i.accessed for i in items),
        "signals": join_multi(i.signal for i in items),
        "source_alt_labels": join_multi(alt_labels),
    }


def read_review(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def merge_with_review(rows: list[dict[str, str]], existing: list[dict[str, str]]) -> tuple[list[dict[str, str]], list[str]]:
    """Ghép cột máy sinh mới với cột keep/note sinh viên đã điền.

    Dòng cũ đã có keep/note mà không còn trong ứng viên mới vẫn được giữ (kèm cảnh báo),
    để không mất quyết định của sinh viên.
    """
    def key(row):
        return (row.get("position", "").strip(), row.get("canonical_proposed", "").strip())

    old = {key(r): r for r in existing}
    merged, warnings = [], []
    seen = set()
    for row in rows:
        previous = old.get(key(row), {})
        for column in REVIEW_HUMAN_COLUMNS:
            row[column] = (previous.get(column) or "").strip()
        merged.append(row)
        seen.add(key(row))
    for row_key, row in old.items():
        if row_key in seen:
            continue
        if any((row.get(c) or "").strip() for c in REVIEW_HUMAN_COLUMNS):
            merged.append({c: (row.get(c) or "") for c in REVIEW_COLUMNS})
            warnings.append(f"{row_key[0]}/{row_key[1]}: không còn trong nguồn nhưng đã có quyết định, giữ nguyên dòng cũ")
    return merged, warnings


def write_review(rows: list[dict[str, str]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=REVIEW_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def main(raw_dir: Path = RAW_SKILLS_DIR, review_path: Path = REVIEW_PATH) -> int:
    rows = [candidate_row(c) for c in build_candidates(load_items(raw_dir))]
    merged, warnings = merge_with_review(rows, read_review(review_path))
    write_review(merged, review_path)
    counts: dict[str, int] = {}
    for row in merged:
        counts[row["position"]] = counts.get(row["position"], 0) + 1
    print(f"Đã ghi {review_path}: " + ", ".join(f"{p} {n}" for p, n in sorted(counts.items())))
    for warning in warnings:
        print(f"[cảnh báo] {warning}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
