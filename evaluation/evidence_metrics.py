"""Chỉ số 3 của ADR 0001 mục 4: Accuracy, macro-F1 của 3 nhãn minh chứng, ma trận nhầm lẫn.

Đặt ở evaluation/ (không ở career_rag/) vì đây là công cụ đo, sản phẩm không cần đến; chiều
phụ thuộc giữ nguyên evaluation/ -> career_rag/. Viết tay, không dùng scikit-learn để không
thêm thư viện.

Quy ước (giống mặc định của scikit-learn để số liệu đối chiếu được):
- Precision/recall/F1 của một nhãn có mẫu số 0 thì lấy 0.
- macro-F1 lấy trung bình trên các nhãn có mặt trong nhãn vàng HOẶC dự đoán (nhãn vắng cả
  hai thì không có nghĩa nên bỏ). Trên bộ nhãn vàng thật, cả 3 nhãn đều có nên macro-F1
  là trung bình đúng 3 nhãn như ADR ghi.
- Bản ghi nhãn vàng chưa gán (`evidence` rỗng/None) bị bỏ qua và được đếm riêng.
- Thiếu dự đoán cho một yêu cầu có nhãn vàng là lỗi (ValueError), không âm thầm coi là
  `missing`, vì như thế sẽ làm đẹp số liệu của backend trả thiếu.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from career_rag.matching.schema import EVIDENCE, EVIDENCE_LABELS, SkillEvidence

PairKey = tuple[str, str]  # (cv_id, jd_id)


@dataclass(frozen=True)
class LabelScores:
    precision: float
    recall: float
    f1: float
    support: int


@dataclass(frozen=True)
class EvidenceMetrics:
    n: int
    accuracy: float
    macro_f1: float
    per_label: dict[str, LabelScores]
    # confusion[nhãn vàng][nhãn dự đoán] = số lượng; luôn đủ 3x3 theo EVIDENCE_LABELS.
    confusion: dict[str, dict[str, int]]
    macro_labels: tuple[str, ...]
    skipped_unlabeled: int = 0
    unverified_quotes: int = 0
    extra_predictions: list[str] = field(default_factory=list)


def _safe_div(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def compute_metrics(gold: Sequence[str], predicted: Sequence[str]) -> EvidenceMetrics:
    """Tính Accuracy, macro-F1, điểm từng nhãn và ma trận nhầm lẫn từ hai dãy nhãn cùng độ dài."""
    if len(gold) != len(predicted):
        raise ValueError(f"Số nhãn vàng ({len(gold)}) khác số dự đoán ({len(predicted)})")
    if not gold:
        raise ValueError("Không có mẫu nào để đánh giá")
    bad = sorted({label for label in (*gold, *predicted) if label not in EVIDENCE})
    if bad:
        raise ValueError(f"Nhãn không hợp lệ: {bad}; chỉ nhận {list(EVIDENCE_LABELS)}")

    confusion = {g: {p: 0 for p in EVIDENCE_LABELS} for g in EVIDENCE_LABELS}
    for g, p in zip(gold, predicted):
        confusion[g][p] += 1

    per_label: dict[str, LabelScores] = {}
    for label in EVIDENCE_LABELS:
        true_positive = confusion[label][label]
        predicted_count = sum(confusion[g][label] for g in EVIDENCE_LABELS)
        support = sum(confusion[label].values())
        precision = _safe_div(true_positive, predicted_count)
        recall = _safe_div(true_positive, support)
        f1 = _safe_div(2 * precision * recall, precision + recall)
        per_label[label] = LabelScores(precision, recall, f1, support)

    present = set(gold) | set(predicted)
    macro_labels = tuple(label for label in EVIDENCE_LABELS if label in present)
    correct = sum(confusion[label][label] for label in EVIDENCE_LABELS)
    return EvidenceMetrics(
        n=len(gold),
        accuracy=correct / len(gold),
        macro_f1=sum(per_label[label].f1 for label in macro_labels) / len(macro_labels),
        per_label=per_label,
        confusion=confusion,
        macro_labels=macro_labels,
    )


def evaluate_match_pairs(
    gold_pairs: Iterable[Mapping], predictions: Mapping[PairKey, Sequence[SkillEvidence]]
) -> EvidenceMetrics:
    """So dự đoán với nhãn vàng dạng match_pairs.jsonl.

    `gold_pairs`: các bản ghi {"cv_id", "jd_id", "labels": [{"canonical", "evidence", ...}]}.
    `predictions`: {(cv_id, jd_id): [SkillEvidence, ...]} — đầu ra của bất kỳ
    EvidenceClassifier nào, nên cùng hàm này dùng để so bản rule-based và bản LLM.
    """
    gold: list[str] = []
    predicted: list[str] = []
    skipped = 0
    unverified = 0
    missing_predictions: list[str] = []
    used: set[tuple[str, str, str]] = set()

    for record in gold_pairs:
        key = (record["cv_id"], record["jd_id"])
        by_skill = {evidence.canonical: evidence for evidence in predictions.get(key, ())}
        for label in record.get("labels") or []:
            canonical = label["canonical"]
            gold_label = label.get("evidence")
            if not gold_label:
                skipped += 1
                used.add((*key, canonical))
                continue
            evidence = by_skill.get(canonical)
            if evidence is None:
                missing_predictions.append(f"{key[0]} × {key[1]}: {canonical}")
                continue
            used.add((*key, canonical))
            gold.append(gold_label)
            predicted.append(evidence.evidence)
            if not evidence.quote_verified:
                unverified += 1

    if missing_predictions:
        raise ValueError(
            "Thiếu dự đoán cho các yêu cầu có nhãn vàng:\n- " + "\n- ".join(missing_predictions)
        )

    extra = sorted(
        f"{key[0]} × {key[1]}: {evidence.canonical}"
        for key, evidences in predictions.items()
        for evidence in evidences
        if (*key, evidence.canonical) not in used
    )
    metrics = compute_metrics(gold, predicted)
    return EvidenceMetrics(
        **{**metrics.__dict__, "skipped_unlabeled": skipped, "unverified_quotes": unverified,
           "extra_predictions": extra}
    )


def format_confusion(metrics: EvidenceMetrics) -> str:
    """Ma trận nhầm lẫn dạng bảng Markdown (hàng: nhãn vàng, cột: dự đoán) để chép vào báo cáo."""
    header = "| Vàng \\ Dự đoán | " + " | ".join(EVIDENCE_LABELS) + " |"
    divider = "|---" * (len(EVIDENCE_LABELS) + 1) + "|"
    rows = [
        f"| {g} | " + " | ".join(str(metrics.confusion[g][p]) for p in EVIDENCE_LABELS) + " |"
        for g in EVIDENCE_LABELS
    ]
    return "\n".join([header, divider, *rows])
