"""Lộ trình học theo khoảng cách kỹ năng, có dẫn nguồn học liệu (roadmap tuần 7).

Đầu vào là bảng khoảng cách (career_rag/matching/gap.py) của MỘT cặp CV–JD. Đầu ra là
LearningPath: các bước học, mỗi bước một kỹ năng, kèm học liệu đã được kiểm chứng.

Chọn kỹ năng (tất định, không hỏi mô hình):
- Chỉ kỹ năng `missing` và `partial`. Kỹ năng `evidenced` không bao giờ vào lộ trình.
- Nhóm "chọn một trong nhiều": chỉ lập cho thành viên đang được tính (`counted`); nhóm đã
  có thành viên `evidenced` thì bỏ cả nhóm. Các thành viên khác được nêu là lựa chọn thay thế.
- Thứ tự: bắt buộc trước ưu tiên, `missing` trước `partial`, rồi theo thứ tự trong JD.
  Mức của nhóm lấy theo trọng số nhóm (nhóm có thành viên bắt buộc là bắt buộc).
- Nếu truyền `prerequisites` (thường lấy từ cột prerequisites của skill_taxonomy.csv), kỹ
  năng tiên quyết đang nằm trong lộ trình được đưa lên ngay trước kỹ năng phụ thuộc nó, kể cả
  khi mức ưu tiên thấp hơn; còn lại giữ thứ tự ưu tiên. Có vòng thì bỏ qua cạnh tạo vòng.
- Kỹ năng người dùng tự xác nhận là có (`confirmed_skills`, bước 3 trên giao diện; quyết định
  12/12/2026) được coi như đã có: không vào lộ trình dù nhãn là `missing` hay `partial`. Nhóm
  "chọn một" có thành viên đã xác nhận được coi là đã đáp ứng (bỏ cả nhóm), như với thành viên
  `evidenced`. Kỹ năng tiên quyết đã xác nhận cũng không bị kéo lên (nó không còn trong lộ
  trình). Tên được chuẩn hóa bằng normalizer.normalize_confirmed_skills (cùng hàm với gợi ý
  sửa CV). Các kỹ năng bị bỏ vì xác nhận ghi ở `LearningPath.skipped_confirmed` và
  metadata["n_skipped_confirmed"]. Mặc định rỗng: hành vi như trước. Mẫu prompt không đổi
  (prompt vẫn chỉ chứa kỹ năng cần học), nên lúc đó không tăng PROMPT_VERSION.
Thứ tự bước do code quyết định; mô hình chỉ viết nội dung cho từng bước.

Giai đoạn (13/12/2026, tất định, `LearningStep.stage`, `LearningPath.stages`):
- Giai đoạn 1 "Nền tảng": kỹ năng bắt buộc `missing`.
- Giai đoạn 2 "Củng cố": kỹ năng bắt buộc `partial`, cộng kỹ năng cần củng cố theo phỏng vấn thử
  (`reinforce_skills`, xem dưới).
- Giai đoạn 3 "Nâng cao / lợi thế": kỹ năng ưu tiên (`missing` hoặc `partial`).
- Thứ tự trong lộ trình: theo giai đoạn, rồi bắt buộc trước ưu tiên, `missing` trước `partial`, rồi
  thứ tự JD (khi không có kỹ năng củng cố, đúng bằng thứ tự cũ). Kỹ năng tiên quyết được kéo lên vẫn
  đứng ngay trước kỹ năng phụ thuộc và nhận giai đoạn của kỹ năng đó (có thể kéo vào giai đoạn 1).
- Giai đoạn rỗng không hiện. Mỗi giai đoạn: tổng số tuần cộng từ ước tính của các bước, một câu
  "mục tiêu đầu ra" do mô hình viết (stage_goals; URL bị xóa; thiếu thì dùng câu mẫu
  STAGE_GOAL_FALLBACK và đếm ở metadata["n_stage_goals_fallback"]).
- Trong mỗi bước, học liệu sắp theo mức beginner → intermediate → advanced (sắp ổn định).

Kỹ năng cần củng cố theo phỏng vấn (`reinforce_skills`, 13/12/2026): người dùng tích "Đưa vào lộ
trình học" sau phỏng vấn thử. Kỹ năng có trong bảng khoảng cách thì vào lộ trình ở giai đoạn 2
(giữ giai đoạn 1 nếu vốn là bắt buộc còn thiếu và chưa xác nhận), kể cả khi nhãn CV là `evidenced`,
đã được xác nhận, hoặc nhóm "chọn một" đã đáp ứng — vì phỏng vấn cho thấy cần củng cố. Kỹ năng không
có trong JD bị bỏ qua (metadata["reinforce_not_in_jd"]). Mặc định rỗng: chọn kỹ năng như cũ.

Dẫn nguồn (ADR 0001 mục 4, chỉ số 6 và 8):
- use_rag=True: mỗi kỹ năng truy xuất tối đa config.LEARNING_PATH_DOCS_PER_SKILL học liệu,
  lọc theo vị trí và kỹ năng. Mỗi học liệu được gán một mã (TL1, TL2, ...). Prompt chỉ đưa
  mã, tên, nhà phát hành, tóm tắt — KHÔNG đưa link, để mô hình không có link nào để chép.
- Mô hình chỉ trả mã học liệu. Code ánh xạ mã → (tên, nhà phát hành, url) từ kết quả truy
  xuất. Mã không có trong ngữ cảnh bị loại và ghi vào `dropped_citations`.
- Ràng buộc theo kỹ năng (quyết định 6, bản chặt): mỗi bước chỉ giữ mã học liệu đã được truy
  xuất cho CHÍNH kỹ năng của bước đó (nhóm "chọn một": kỹ năng của bước là thành viên được
  tính, nên học liệu truy xuất cho thành viên đó là hợp lệ). Mã có trong ngữ cảnh nhưng chỉ
  được truy xuất cho kỹ năng khác bị loại và ghi vào `cross_skill_citations`. Một học liệu
  (cùng url, cùng mã) truy xuất được cho nhiều kỹ năng thì hợp lệ ở tất cả các kỹ năng đó.
  Prompt ghi rõ mã được phép cho từng kỹ năng.
- Mọi URL mô hình tự viết trong chữ (lý do, việc cần làm, tóm tắt) bị xóa và đếm ở
  `removed_text_urls`. URL trong đầu ra chỉ có thể đến từ kho học liệu.
- use_rag=False (cấu hình đối chứng): không truy xuất, không có nguồn; đầu ra ghi rõ không có
  nguồn được kiểm chứng. Hai cấu hình dùng chung quy tắc prompt, chỉ khác phần học liệu.

Tìm kiếm web khi kho không có học liệu (13/12/2026, `web_search`, career_rag/rag/web_search.py):
- Chỉ khi use_rag=True và bên gọi truyền `web_search` (app truyền khi .env bật WEB_SEARCH_PROVIDER và
  có khóa; mặc định None là tắt, nên evaluation/ không bị ảnh hưởng). Áp dụng mọi vị trí.
- Chỉ cho kỹ năng mà kho KHÔNG truy xuất được học liệu nào, theo thứ tự bước, tối đa
  config.WEB_SEARCH_MAX_SKILLS kỹ năng, mỗi kỹ năng config.WEB_SEARCH_RESULTS_PER_SKILL kết quả.
  Câu truy vấn chỉ gồm tên kỹ năng và tên vị trí (web_search.build_query), không có nội dung CV.
- Kết quả có mã riêng W1, W2, ...; prompt chỉ có tên, tên miền và đoạn trích (không link); mô hình
  chỉ trả mã, code gắn link. Ràng buộc theo kỹ năng như mã TL (mã W của kỹ năng khác bị loại vào
  `cross_skill_citations`, mã lạ vào `dropped_citations`). Kết quả trùng url học liệu kho bị bỏ.
- Hiển thị tách bạch: `LearningStep.web_sources`, `LearningPath.web_sources` (nhãn WEB_SOURCE_LABEL
  "Nguồn tìm kiếm web, chưa qua duyệt"); `sources`/`has_verified_source` chỉ tính học liệu kho đã
  duyệt. `retrieved_urls` gồm cả URL web đã đưa vào ngữ cảnh (để đo chỉ số 6 vẫn đúng nghĩa).
- Lỗi mạng/hạn mức: dừng tìm tiếp, lộ trình vẫn lập, `web_search_note` = WEB_SEARCH_FAILED_NOTE.

Vị trí khác (`custom_position=True`, vị trí không có trong danh mục, chưa được đánh giá định
lượng): `position` là tên vị trí dạng văn bản, chỉ dùng trong prompt. Truy xuất KHÔNG lọc theo
vị trí, chỉ chạy cho kỹ năng có tên chuẩn trong danh mục (khi truyền `taxonomy`) và chỉ giữ học
liệu có siêu dữ liệu kỹ năng đúng tên chuẩn đó. Kỹ năng giữ nguyên tên JD (không có trong danh
mục) không truy xuất gì; bước của nó ghi STEP_NO_KB_DOCS_NOTE. Quy tắc gắn nguồn bằng mã và xóa
URL tự viết giữ nguyên, nên mô hình vẫn không thể đưa link vào đầu ra, kể cả khi tắt RAG.
Mặc định False: hành vi và prompt của vị trí trong danh mục không đổi.

Không bịa hồ sơ: prompt chỉ chứa tên kỹ năng, mức yêu cầu và nhãn minh chứng; không chứa
nội dung CV, không liệt kê kỹ năng người dùng đã có, và cấm khẳng định người dùng có kinh nghiệm.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

from pydantic import BaseModel, Field

from career_rag import config, llm
from career_rag.matching.gap import LEVEL_WEIGHTS, GapItem, GapReport
from career_rag.matching.normalizer import SkillTaxonomy, match_key, normalize_confirmed_skills
from career_rag.matching.schema import EVIDENCE_DISPLAY, LEVEL_DISPLAY
from career_rag.rag import retriever
from career_rag.rag.citations import extract_urls, normalize_url
from career_rag.rag.learning_io import LEVEL_DISPLAY as LEARNING_LEVEL_DISPLAY
from career_rag.rag.retriever import RetrievedDoc
from career_rag.rag.web_search import WebHit, WebSearcher, build_query

# Đổi nội dung prompt thì tăng phiên bản: phiên bản nằm trong prompt nên cache cũ tự hết hiệu
# lực, và kết quả đo ở evaluation/results/ ghi kèm phiên bản này.
# v3 (13/12/2026): kỹ năng chia ba giai đoạn, mỗi giai đoạn một câu mục tiêu đầu ra (stage_goals);
# kỹ năng cần củng cố theo phỏng vấn thử.
PROMPT_VERSION = "learning-path-v3"
CACHE_NAMESPACE = "learning_path"
RESOURCE_ID_PREFIX = "TL"
WEB_RESOURCE_ID_PREFIX = "W"

TARGET_EVIDENCE: tuple[str, ...] = ("missing", "partial")

# Ba giai đoạn của lộ trình (code quyết định, xem docstring module).
STAGE_FOUNDATION = 1
STAGE_REINFORCE = 2
STAGE_ADVANCED = 3
STAGE_TITLES: dict[int, str] = {
    STAGE_FOUNDATION: "Nền tảng",
    STAGE_REINFORCE: "Củng cố",
    STAGE_ADVANCED: "Nâng cao / lợi thế",
}
# Thứ tự hiển thị học liệu trong một bước; học liệu thiếu mức độ xếp như beginner (kho bắt buộc
# có cột level nên hiếm gặp) để giữ nguyên thứ tự truy xuất.
RESOURCE_LEVEL_ORDER: dict[str, int] = {"beginner": 0, "intermediate": 1, "advanced": 2}

NO_REQUIREMENTS_MESSAGE = "JD chưa có yêu cầu kỹ năng nào nên chưa lập được lộ trình."
NOTHING_TO_LEARN_MESSAGE = (
    "CV đã có minh chứng cho mọi kỹ năng JD yêu cầu; không có kỹ năng nào cần đưa vào lộ trình."
)
NO_RAG_MESSAGE = (
    "Lộ trình này sinh KHÔNG dùng RAG: không truy xuất học liệu, không có nguồn được kiểm chứng."
)
NO_DOCS_MESSAGE = (
    "Không tìm thấy học liệu phù hợp trong kho cho kỹ năng nào; lộ trình không có nguồn để dẫn."
)
ALL_CONFIRMED_MESSAGE = (
    "Mọi kỹ năng CV còn thiếu minh chứng đều đã được bạn xác nhận là có, nên không còn kỹ năng "
    "nào cần đưa vào lộ trình. Hãy bổ sung minh chứng cho các kỹ năng đó vào CV (xem phần gợi ý "
    "sửa CV)."
)
SKIPPED_CONFIRMED_NOTE = "Không đưa vào lộ trình vì bạn đã xác nhận là có: {skills}."
STEP_NO_DOCS_NOTE = "Kho học liệu chưa có tài liệu phù hợp cho kỹ năng này."
STEP_NO_KB_DOCS_NOTE = "Chưa có học liệu trong kho cho kỹ năng này."
STEP_NO_VALID_CITATION_NOTE = "Chưa có học liệu được kiểm chứng cho bước này."
STEP_MISSING_FROM_MODEL_NOTE = "Mô hình không trả về nội dung cho kỹ năng này."
NO_DOCS_WEB_MESSAGE = (
    "Không tìm thấy học liệu phù hợp trong kho cho kỹ năng nào; học liệu có trong lộ trình lấy từ "
    "tìm kiếm web, chưa qua duyệt."
)
# Tìm kiếm web khi kho không có học liệu (việc A).
WEB_SOURCE_LABEL = "Nguồn tìm kiếm web, chưa qua duyệt"
KB_SOURCE_LABEL = "Học liệu trong kho (đã duyệt)"
STEP_WEB_ONLY_NOTE = (
    "Kho chưa có học liệu phù hợp cho kỹ năng này; học liệu dưới đây lấy từ tìm kiếm web, chưa qua duyệt."
)
WEB_SEARCH_FAILED_NOTE = "Không tìm được học liệu trên web lúc này."
WEB_SEARCH_LIMIT_NOTE = (
    "Chỉ tìm trên web cho {n} kỹ năng đầu tiên chưa có học liệu trong kho (giới hạn để tiết kiệm "
    "hạn mức tìm kiếm)."
)
STAGE_GOAL_FALLBACK = (
    "Học xong các bước của giai đoạn và tự làm một sản phẩm nhỏ áp dụng {skills} để có minh chứng."
)
REINFORCE_STEP_NOTE = "Đưa vào lộ trình theo kết quả phỏng vấn thử: bạn có thể cần củng cố kỹ năng này."
REINFORCED_NOTE = "Thêm vào lộ trình theo kết quả phỏng vấn thử (cần củng cố): {skills}."


# ---------------------------------------------------------------- schema Structured Output

class StepDraft(BaseModel):
    """Nội dung mô hình viết cho một kỹ năng."""

    skill: str = Field(description="Tên kỹ năng, chép đúng như trong danh sách")
    reason: str = Field(description="Vì sao cần học kỹ năng này cho vị trí, 1–2 câu")
    actions: list[str] = Field(default_factory=list, description="2–4 việc cụ thể cần làm")
    estimated_weeks: int | None = Field(
        default=None, ge=0, description="Số tuần ước tính, học bán thời gian"
    )
    resource_ids: list[str] = Field(
        default_factory=list,
        description="Mã học liệu (ví dụ TL1) lấy từ danh sách học liệu; không có thì để trống",
    )


class StageGoalDraft(BaseModel):
    """Mục tiêu đầu ra của một giai đoạn, do mô hình viết."""

    stage: int = Field(description="Số giai đoạn (1, 2 hoặc 3) như trong danh sách")
    goal: str = Field(description="Một câu mục tiêu đầu ra, ví dụ một sản phẩm nhỏ tự làm để chứng minh")


class LearningPathDraft(BaseModel):
    """Schema Structured Output: một bước cho mỗi kỹ năng, một mục tiêu cho mỗi giai đoạn."""

    summary: str = Field(default="", description="Tóm tắt lộ trình, 1–2 câu")
    steps: list[StepDraft]
    stage_goals: list[StageGoalDraft] = Field(
        default_factory=list, description="Một mục tiêu đầu ra cho mỗi giai đoạn có trong danh sách"
    )


# ---------------------------------------------------------------- kết quả

@dataclass(frozen=True)
class LearningTarget:
    """Một kỹ năng cần đưa vào lộ trình, đã xác định mức ưu tiên."""

    skill: str
    level: str
    evidence: str
    alternatives: tuple[str, ...] = ()
    stage: int = 0
    reinforce: bool = False


@dataclass(frozen=True)
class LearningStep:
    """Một bước của lộ trình. `sources` chỉ chứa học liệu có trong ngữ cảnh đã truy xuất."""

    order: int
    skill: str
    level: str
    evidence: str
    reason: str
    actions: tuple[str, ...]
    estimated_weeks: int | None
    resource_ids: tuple[str, ...]
    sources: tuple[dict[str, str], ...]
    alternatives: tuple[str, ...] = ()
    note: str = ""
    stage: int = 0
    reinforce: bool = False
    web_sources: tuple[dict[str, str], ...] = ()

    @property
    def has_verified_source(self) -> bool:
        """Có học liệu trong kho (đã duyệt). Kết quả tìm kiếm web không tính là đã kiểm chứng."""
        return bool(self.sources)


@dataclass(frozen=True)
class LearningStage:
    """Một giai đoạn của lộ trình: tổng số tuần cộng từ các bước, mục tiêu đầu ra.

    `total_weeks` None khi không bước nào có ước tính; `goal_from_model` False khi mô hình không
    viết mục tiêu và code dùng câu mẫu STAGE_GOAL_FALLBACK.
    """

    number: int
    title: str
    goal: str
    total_weeks: int | None
    skills: tuple[str, ...]
    goal_from_model: bool = True


@dataclass(frozen=True)
class LearningPath:
    """Lộ trình học và mọi thông tin cần để kiểm chứng nguồn.

    - `sources`: học liệu đã được trích dẫn trong lộ trình (không trùng url).
    - `retrieved_sources`: mọi học liệu đã đưa vào ngữ cảnh (để đo chỉ số 6).
    - `dropped_citations`: mã học liệu mô hình trích nhưng không có trong ngữ cảnh, dạng
      "<kỹ năng>: <mã>".
    - `cross_skill_citations`: mã có trong ngữ cảnh nhưng không được truy xuất cho kỹ năng của
      bước trích nó (đã bị loại), cùng dạng "<kỹ năng>: <mã>".
    - `removed_text_urls`: số URL mô hình tự viết vào chữ và đã bị xóa.
    - `dropped_skills`: kỹ năng mô hình viết thêm mà không có trong danh sách cần học.
    - `skipped_confirmed`: kỹ năng lẽ ra vào lộ trình nhưng bị bỏ vì người dùng đã xác nhận là có.
    """

    position: str
    use_rag: bool
    steps: tuple[LearningStep, ...] = ()
    summary: str = ""
    message: str = ""
    sources: tuple[dict[str, str], ...] = ()
    retrieved_sources: tuple[dict[str, str], ...] = ()
    dropped_citations: tuple[str, ...] = ()
    cross_skill_citations: tuple[str, ...] = ()
    removed_text_urls: int = 0
    dropped_skills: tuple[str, ...] = ()
    skipped_confirmed: tuple[str, ...] = ()
    stages: tuple[LearningStage, ...] = ()
    reinforced: tuple[str, ...] = ()
    web_sources: tuple[dict[str, str], ...] = ()
    retrieved_web_sources: tuple[dict[str, str], ...] = ()
    web_search_note: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def is_empty(self) -> bool:
        return not self.steps

    @property
    def reinforced_note(self) -> str:
        """Câu ghi kỹ năng thêm vào theo phỏng vấn; rỗng nếu không có."""
        if not self.reinforced:
            return ""
        return REINFORCED_NOTE.format(skills=", ".join(self.reinforced))

    def steps_in_stage(self, number: int) -> tuple[LearningStep, ...]:
        return tuple(step for step in self.steps if step.stage == number)

    @property
    def skipped_confirmed_note(self) -> str:
        """Câu ghi kỹ năng bị bỏ vì người dùng đã xác nhận; rỗng nếu không bỏ kỹ năng nào."""
        if not self.skipped_confirmed:
            return ""
        return SKIPPED_CONFIRMED_NOTE.format(skills=", ".join(self.skipped_confirmed))

    @property
    def retrieved_urls(self) -> list[str]:
        """Mọi URL đã đưa vào ngữ cảnh: học liệu kho và kết quả tìm kiếm web (để đo chỉ số 6)."""
        return [source["url"] for source in self.retrieved_sources + self.retrieved_web_sources]

    def to_rows(self) -> list[dict[str, str]]:
        """Các dòng hiển thị (tiếng Việt), mỗi bước một dòng."""
        rows = []
        for step in self.steps:
            rows.append({
                "Giai đoạn": STAGE_TITLES.get(step.stage, ""),
                "Bước": str(step.order),
                "Kỹ năng": step.skill,
                "Mức yêu cầu": LEVEL_DISPLAY[step.level],
                "Hiện trạng trong CV": EVIDENCE_DISPLAY[step.evidence],
                "Lý do": step.reason,
                "Việc cần làm": "; ".join(step.actions),
                "Thời gian ước tính": (
                    f"{step.estimated_weeks} tuần" if step.estimated_weeks is not None else ""
                ),
                "Học liệu": "; ".join(f"{s['title']} ({s['url']})" for s in step.sources),
                WEB_SOURCE_LABEL: "; ".join(f"{s['title']} ({s['url']})" for s in step.web_sources),
                "Ghi chú": step.note,
            })
        return rows

    def to_markdown(self) -> str:
        """Bản Markdown để hiển thị; mọi link trong đây đều lấy từ kho học liệu."""
        lines = [f"## Lộ trình học cho vị trí {self.position}"]
        if self.message:
            lines.append(f"_{self.message}_")
        if self.summary:
            lines.append(self.summary)
        if self.web_search_note:
            lines.append(f"_{self.web_search_note}_")
        if self.skipped_confirmed:
            lines.append(f"_{self.skipped_confirmed_note}_")
        if self.reinforced:
            lines.append(f"_{self.reinforced_note}_")
        stages = {stage.number: stage for stage in self.stages}
        current_stage: int | None = None
        for step in self.steps:
            if step.stage != current_stage and step.stage in stages:
                current_stage = step.stage
                stage = stages[step.stage]
                weeks = f" — {stage.total_weeks} tuần" if stage.total_weeks is not None else ""
                lines.append(f"## Giai đoạn {stage.number}. {stage.title}{weeks}")
                if stage.goal:
                    lines.append(f"Mục tiêu đầu ra: {stage.goal}")
            lines.append(
                f"### Bước {step.order}. {step.skill} "
                f"({LEVEL_DISPLAY[step.level]} — {EVIDENCE_DISPLAY[step.evidence]})"
            )
            if step.reason:
                lines.append(step.reason)
            if step.reinforce:
                lines.append(f"_{REINFORCE_STEP_NOTE}_")
            if step.alternatives:
                lines.append("JD chấp nhận thay bằng: " + ", ".join(step.alternatives) + ".")
            lines.extend(f"- {action}" for action in step.actions)
            if step.estimated_weeks is not None:
                lines.append(f"Thời gian ước tính: {step.estimated_weeks} tuần.")
            if step.sources:
                lines.append("Học liệu:")
                lines.extend(
                    f"- [{s['title']}]({s['url']}) — {s['publisher']}" for s in step.sources
                )
            elif step.note:
                lines.append(f"_{step.note}_")
            if step.web_sources:
                lines.append(f"{WEB_SOURCE_LABEL}:")
                lines.extend(
                    f"- [{s['title']}]({s['url']}) — {s['publisher']}" for s in step.web_sources
                )
        return "\n\n".join(lines)


# ---------------------------------------------------------------- chọn và sắp kỹ năng

def _target_level(item: GapItem) -> str:
    # Trọng số của nhóm là trọng số lớn nhất trong nhóm, nên nhóm có thành viên bắt buộc
    # được coi là bắt buộc dù thành viên được tính chỉ là ưu tiên.
    return "required" if item.weight >= LEVEL_WEIGHTS["required"] else item.requirement.level


def _base_stage(level: str, evidence: str, reinforce: bool) -> int:
    """Giai đoạn theo mức và nhãn (xem docstring module), trước khi kéo kỹ năng tiên quyết."""
    if level == "required" and evidence == "missing":
        return STAGE_FOUNDATION
    if reinforce or level == "required":
        return STAGE_REINFORCE
    return STAGE_ADVANCED


def select_targets(
    gap_report: GapReport,
    prerequisites: Mapping[str, Iterable[str]] | None = None,
    confirmed: Iterable[str] = (),
    reinforce: Iterable[str] = (),
) -> list[LearningTarget]:
    """Các kỹ năng cần học, đã sắp thứ tự và gắn giai đoạn (xem docstring module). Không gọi mô hình.

    `confirmed`: tên kỹ năng đã xác nhận (đã chuẩn hóa); so theo match_key. Kỹ năng đã xác nhận
    và mọi nhóm "chọn một" có thành viên đã xác nhận bị bỏ.
    `reinforce`: kỹ năng cần củng cố theo phỏng vấn thử (đã chuẩn hóa). Kỹ năng có trong bảng
    khoảng cách thì luôn vào lộ trình (giai đoạn 2, hoặc giữ giai đoạn 1 nếu vốn là bắt buộc còn
    thiếu), kể cả khi nhãn CV là evidenced, đã được xác nhận, hay nhóm "chọn một" đã đáp ứng.
    """
    confirmed_keys = {match_key(skill) for skill in confirmed}
    reinforce_keys = {match_key(skill) for skill in reinforce}
    group_members: dict[str, list[str]] = {}
    confirmed_groups: set[str] = set()
    for item in gap_report.items:
        group = item.requirement.group
        if group:
            group_members.setdefault(group, []).append(item.requirement.canonical)
            if match_key(item.requirement.canonical) in confirmed_keys:
                confirmed_groups.add(group)

    evidence_rank = {"missing": 0, "partial": 1, "evidenced": 2}
    candidates: list[tuple[tuple[int, int, int, int], LearningTarget]] = []
    seen: set[str] = set()
    for index, item in enumerate(gap_report.items):
        skill = item.requirement.canonical
        key_skill = match_key(skill)
        evidence = item.evidence.evidence
        is_reinforce = key_skill in reinforce_keys
        if key_skill in seen:
            continue
        if not is_reinforce:
            if not item.counted or evidence not in TARGET_EVIDENCE:
                continue
            if key_skill in confirmed_keys or (item.requirement.group or "") in confirmed_groups:
                continue
        level = _target_level(item) if item.counted else item.requirement.level
        # Kỹ năng đã xác nhận được coi như đã có: nếu vẫn vào lộ trình (do phỏng vấn) thì không
        # còn là "bắt buộc còn thiếu" của giai đoạn 1.
        stage_evidence = "partial" if key_skill in confirmed_keys and evidence == "missing" else evidence
        stage = _base_stage(level, stage_evidence, is_reinforce)
        alternatives = tuple(
            other for other in group_members.get(item.requirement.group or "", []) if other != skill
        )
        sort_key = (stage, 0 if level == "required" else 1, evidence_rank.get(evidence, 3), index)
        seen.add(key_skill)
        candidates.append((sort_key, LearningTarget(
            skill, level, evidence, alternatives, stage=stage, reinforce=is_reinforce,
        )))
    ordered = [target for _, target in sorted(candidates, key=lambda pair: pair[0])]
    if prerequisites:
        ordered = _apply_prerequisites(ordered, prerequisites)
    return _effective_stages(ordered)


def _effective_stages(targets: list[LearningTarget]) -> list[LearningTarget]:
    """Kỹ năng tiên quyết được kéo lên đứng ngay trước kỹ năng phụ thuộc nhận giai đoạn của kỹ năng
    đó (có thể là giai đoạn 1). Lấy min từ cuối lên: danh sách đã sắp theo giai đoạn, chỉ kỹ năng
    được kéo lên mới đứng trước kỹ năng có giai đoạn nhỏ hơn, nên các giai đoạn vẫn liền mạch."""
    result: list[LearningTarget] = []
    current = STAGE_ADVANCED + 1
    for target in reversed(targets):
        current = min(current, target.stage)
        result.append(target if target.stage == current else replace(target, stage=current))
    return list(reversed(result))


def _apply_prerequisites(
    targets: list[LearningTarget], prerequisites: Mapping[str, Iterable[str]]
) -> list[LearningTarget]:
    """Duyệt theo thứ tự ưu tiên; trước khi xếp một kỹ năng thì xếp các tiên quyết của nó
    (cũng đang nằm trong lộ trình) ngay trước nó. Chỉ xét tiên quyết trực tiếp giữa các kỹ năng
    trong lộ trình; gặp vòng thì bỏ qua cạnh tạo vòng."""
    by_skill = {target.skill: target for target in targets}
    rank = {target.skill: index for index, target in enumerate(targets)}
    placed: set[str] = set()
    visiting: set[str] = set()
    result: list[LearningTarget] = []

    def place(skill: str) -> None:
        if skill in placed or skill in visiting:
            return
        visiting.add(skill)
        needed = sorted(
            {p for p in prerequisites.get(skill, ()) if p in by_skill and p != skill},
            key=rank.__getitem__,
        )
        for prerequisite in needed:
            place(prerequisite)
        visiting.discard(skill)
        placed.add(skill)
        result.append(by_skill[skill])

    for target in targets:
        place(target.skill)
    return result


# ---------------------------------------------------------------- truy xuất

@dataclass
class _Context:
    """Học liệu đã truy xuất, gán mã TL1, TL2, ... theo thứ tự xuất hiện, không trùng url."""

    docs: dict[str, RetrievedDoc] = field(default_factory=dict)
    by_skill: dict[str, list[str]] = field(default_factory=dict)
    _id_by_url: dict[str, str] = field(default_factory=dict)
    # Kết quả tìm kiếm web cho kỹ năng kho không có học liệu: mã W1, W2, ... (việc A).
    web: dict[str, WebHit] = field(default_factory=dict)
    web_by_skill: dict[str, list[str]] = field(default_factory=dict)
    _web_id_by_url: dict[str, str] = field(default_factory=dict)

    def add_web(self, skill: str, hit: WebHit) -> None:
        """Thêm một kết quả web cho `skill`; bỏ nếu trùng url với học liệu trong kho."""
        key = normalize_url(hit.url)
        if any(normalize_url(doc.url) == key for doc in self.docs.values()):
            return
        resource_id = self._web_id_by_url.get(key)
        if resource_id is None:
            resource_id = f"{WEB_RESOURCE_ID_PREFIX}{len(self.web) + 1}"
            self._web_id_by_url[key] = resource_id
            self.web[resource_id] = hit
        ids = self.web_by_skill.setdefault(skill, [])
        if resource_id not in ids:
            ids.append(resource_id)

    def allowed(self, skill: str) -> list[str]:
        """Mã được phép trích cho `skill`: học liệu kho rồi kết quả web truy xuất cho chính nó."""
        return [*self.by_skill.get(skill, ()), *self.web_by_skill.get(skill, ())]

    @property
    def has_resources(self) -> bool:
        return bool(self.docs or self.web)

    def add(self, skill: str, doc: RetrievedDoc) -> None:
        resource_id = self._id_by_url.get(doc.url)
        if resource_id is None:
            resource_id = f"{RESOURCE_ID_PREFIX}{len(self.docs) + 1}"
            self._id_by_url[doc.url] = resource_id
            self.docs[resource_id] = doc
        ids = self.by_skill.setdefault(skill, [])
        if resource_id not in ids:
            ids.append(resource_id)


def retrieval_query(skill: str) -> str:
    """Câu truy vấn cho một kỹ năng; vị trí và kỹ năng đã lọc bằng siêu dữ liệu."""
    return f"Tài liệu học {skill}"


def _retrieve(
    targets: Sequence[LearningTarget],
    position: str | None,
    level: str | Sequence[str] | None,
    language: str | Sequence[str] | None,
    k: int,
    collection: Any,
    custom_position: bool = False,
    taxonomy: SkillTaxonomy | None = None,
) -> _Context:
    """Truy xuất học liệu cho từng kỹ năng. Vị trí khác: không lọc vị trí, bỏ kỹ năng ngoài
    danh mục, chỉ giữ học liệu gắn đúng kỹ năng (xem docstring module)."""
    context = _Context()
    wanted = [
        target for target in targets
        if not (custom_position and taxonomy is not None and target.skill not in taxonomy)
    ]

    def fetch(target: LearningTarget) -> Any:
        return retriever.retrieve_context(
            retrieval_query(target.skill), use_rag=True,
            position=None if custom_position else position,
            skills=[target.skill], level=level, language=language, k=k, collection=collection,
        )

    # Truy xuất các kỹ năng song song; ghép kết quả theo đúng thứ tự kỹ năng như trước.
    results = dict(zip((t.skill for t in wanted), retriever.map_parallel(fetch, wanted)))
    for target in targets:
        context.by_skill.setdefault(target.skill, [])
        result = results.get(target.skill)
        if result is None:
            continue
        for doc in result.docs:
            if custom_position and target.skill not in doc.skills:
                continue
            context.add(target.skill, doc)
    return context


# ---------------------------------------------------------------- prompt

def _doc_block(resource_id: str, doc: RetrievedDoc, skills: Sequence[str]) -> str:
    """Mô tả một học liệu cho prompt: không có link (link do code gắn sau)."""
    meta = doc.metadata
    parts = [f"[{resource_id}] {doc.title} — {doc.publisher}"]
    parts.append(f"Dạy: {', '.join(doc.skills) or ', '.join(skills)}")
    level = meta.get("level")
    if level:
        parts.append(f"Mức độ: {LEARNING_LEVEL_DISPLAY.get(level, level)}")
    if meta.get("duration_hours") is not None:
        parts.append(f"Thời lượng: {float(meta['duration_hours']):g} giờ")
    if meta.get("language"):
        parts.append(f"Ngôn ngữ: {meta['language']}")
    summary = _summary_from_document(doc.document)
    if summary:
        parts.append(f"Tóm tắt: {summary}")
    return "\n".join(parts)


def _web_block(resource_id: str, hit: WebHit) -> str:
    """Mô tả một kết quả web cho prompt: tên, tên miền, đoạn trích; không có link."""
    parts = [f"[{resource_id}] {hit.title} — {hit.domain}"]
    if hit.snippet:
        parts.append(f"Trích đoạn: {hit.snippet}")
    return "\n".join(parts)


def _summary_from_document(document: str) -> str:
    for line in (document or "").splitlines():
        if line.startswith("Tóm tắt:"):
            return line.removeprefix("Tóm tắt:").strip()
    return ""


def build_prompt(
    position: str, targets: Sequence[LearningTarget], context: _Context | None
) -> str:
    """Prompt lập lộ trình. `context` None là cấu hình không RAG.

    Kỹ năng được nhóm theo giai đoạn (do code chia); mô hình viết một mục tiêu đầu ra cho mỗi
    giai đoạn. Prompt không chứa nội dung CV.
    """
    skill_lines = []
    current_stage: int | None = None
    for number, target in enumerate(targets, start=1):
        if target.stage in STAGE_TITLES and target.stage != current_stage:
            current_stage = target.stage
            skill_lines.append(f"Giai đoạn {target.stage} — {STAGE_TITLES[target.stage]}:")
        status = (
            "CV chưa nhắc tới" if target.evidence == "missing"
            else "CV mới liệt kê tên, chưa có minh chứng đã sử dụng" if target.evidence == "partial"
            else "CV có nhắc tới"
        )
        if target.reinforce:
            status += "; phỏng vấn thử cho thấy cần củng cố"
        line = f"{number}. {target.skill} — {LEVEL_DISPLAY[target.level]} — {status}"
        if target.alternatives:
            line += f" (JD chấp nhận thay bằng: {', '.join(target.alternatives)})"
        if context is not None and context.has_resources:
            allowed = context.allowed(target.skill)
            line += f" — mã học liệu được dùng: {', '.join(allowed) if allowed else 'không có'}"
        skill_lines.append(line)

    rules = (
        f"[{PROMPT_VERSION}]\n"
        f"Bạn là cố vấn học tập, lập lộ trình học cho một người muốn ứng tuyển vị trí {position}.\n"
        "Danh sách kỹ năng cần bổ sung dưới đây đã được sắp theo thứ tự ưu tiên và chia giai đoạn.\n"
        "Quy tắc:\n"
        "- Viết đúng một bước cho mỗi kỹ năng trong danh sách, chép đúng tên kỹ năng.\n"
        "- Chỉ nói về các kỹ năng trong danh sách. Không thêm kỹ năng khác, không nhận xét "
        "người dùng đã có kỹ năng nào.\n"
        "- Không khẳng định người dùng có kinh nghiệm hay đã thành thạo bất cứ thứ gì. Với "
        "kỹ năng 'CV mới liệt kê tên', gợi ý cách tạo minh chứng sử dụng (ví dụ một dự án nhỏ), "
        "không suy ra trình độ hiện tại.\n"
        "- reason: 1–2 câu, vì sao kỹ năng cần cho vị trí. actions: 2–4 việc cụ thể, làm được. "
        "estimated_weeks: số tuần ước tính nếu học bán thời gian.\n"
        "- stage_goals: mỗi giai đoạn có trong danh sách viết đúng một câu mục tiêu đầu ra, ví dụ "
        "một sản phẩm nhỏ người học tự làm để chứng minh đã học xong giai đoạn đó. Không khẳng "
        "định người dùng đã có kỹ năng, dự án hay sản phẩm nào.\n"
        "- Với kỹ năng 'phỏng vấn thử cho thấy cần củng cố': gợi ý ôn lại và luyện tập có chủ đích, "
        "không suy ra trình độ hiện tại.\n"
        "- Không viết bất kỳ link hay URL nào trong mọi trường.\n"
    )
    if context is None:
        resources = (
            "Không có danh sách học liệu. Để resource_ids trống cho mọi bước.\n"
        )
    elif not context.has_resources:
        resources = (
            "Danh sách học liệu: trống. Để resource_ids trống cho mọi bước.\n"
        )
    else:
        blocks = []
        for resource_id, doc in context.docs.items():
            skills = [s for s, ids in context.by_skill.items() if resource_id in ids]
            blocks.append(_doc_block(resource_id, doc, skills))
        resources = (
            "- resource_ids: CHỈ dùng các mã ghi ở mục 'mã học liệu được dùng' của chính kỹ "
            f"năng đó (ví dụ {RESOURCE_ID_PREFIX}1); mã của kỹ năng khác sẽ bị loại. Kỹ năng "
            "ghi 'không có' thì để trống, không tự nghĩ ra học liệu khác.\n\n"
            "Danh sách học liệu:\n" + ("\n\n".join(blocks) if blocks else "(kho không có)") + "\n"
        )
        if context.web:
            web_blocks = [_web_block(resource_id, hit) for resource_id, hit in context.web.items()]
            resources += (
                f"\nKết quả tìm kiếm web (mã {WEB_RESOURCE_ID_PREFIX}..., chưa qua duyệt, chỉ dùng "
                "cho kỹ năng kho không có học liệu; dùng theo đúng mục 'mã học liệu được dùng'):\n"
                + "\n\n".join(web_blocks) + "\n"
            )
    return f"{rules}{resources}\nKỹ năng cần bổ sung:\n" + "\n".join(skill_lines)


# ---------------------------------------------------------------- hậu kiểm

def _strip_urls(text: str) -> tuple[str, int]:
    """Xóa mọi URL mô hình tự viết; trả về chữ đã làm sạch và số URL đã xóa."""
    removed = 0
    urls = extract_urls(text)
    while urls:
        for url in urls:
            removed += text.count(url)
            text = text.replace(url, "")
        urls = extract_urls(text)
    if removed:
        text = " ".join(text.split())
    return text.strip(), removed


@dataclass
class _Assembled:
    steps: list[LearningStep]
    summary: str
    dropped_citations: list[str]
    cross_skill_citations: list[str]
    removed_text_urls: int
    dropped_skills: list[str]
    stages: list[LearningStage] = field(default_factory=list)


def _assemble(
    targets: Sequence[LearningTarget],
    draft: LearningPathDraft,
    context: _Context | None,
    no_docs_note: str = STEP_NO_DOCS_NOTE,
) -> _Assembled:
    drafts: dict[str, StepDraft] = {}
    target_keys = {match_key(target.skill) for target in targets}
    dropped_skills: list[str] = []
    for step in draft.steps:
        key = match_key(step.skill)
        if key not in target_keys:
            dropped_skills.append(step.skill)
            continue
        drafts.setdefault(key, step)

    summary, removed_urls = _strip_urls(draft.summary)
    dropped_citations: list[str] = []
    cross_skill_citations: list[str] = []
    steps: list[LearningStep] = []
    for order, target in enumerate(targets, start=1):
        step_draft = drafts.get(match_key(target.skill))
        if step_draft is None:
            steps.append(LearningStep(
                order=order, skill=target.skill, level=target.level, evidence=target.evidence,
                reason="", actions=(), estimated_weeks=None, resource_ids=(), sources=(),
                alternatives=target.alternatives, note=STEP_MISSING_FROM_MODEL_NOTE,
                stage=target.stage, reinforce=target.reinforce,
            ))
            continue

        reason, removed = _strip_urls(step_draft.reason)
        removed_urls += removed
        actions: list[str] = []
        for action in step_draft.actions:
            clean, removed = _strip_urls(action)
            removed_urls += removed
            if clean:
                actions.append(clean)

        # Chỉ học liệu truy xuất cho chính kỹ năng này; học liệu trùng url truy xuất cho nhiều
        # kỹ năng có chung một mã và mã đó nằm trong by_skill của từng kỹ năng.
        # Kết quả web theo cùng luật: chỉ mã W truy xuất cho chính kỹ năng này.
        allowed_ids = set(context.allowed(target.skill)) if context is not None else set()
        valid_ids: list[str] = []
        web_ids: list[str] = []
        for raw_id in step_draft.resource_ids:
            resource_id = raw_id.strip().strip("[]").upper()
            if context is None or (resource_id not in context.docs and resource_id not in context.web):
                dropped_citations.append(f"{target.skill}: {raw_id}")
            elif resource_id not in allowed_ids:
                cross_skill_citations.append(f"{target.skill}: {raw_id}")
            elif resource_id in context.web:
                if resource_id not in web_ids:
                    web_ids.append(resource_id)
            elif resource_id not in valid_ids:
                valid_ids.append(resource_id)
        if context is not None:
            # Học liệu trong một bước: beginner → intermediate → advanced (sắp ổn định).
            valid_ids.sort(key=lambda i: RESOURCE_LEVEL_ORDER.get(
                str(context.docs[i].metadata.get("level") or "beginner"), 0
            ))
        sources = tuple(context.docs[i].as_source() for i in valid_ids) if context else ()
        web_sources = tuple(context.web[i].as_source() for i in web_ids) if context else ()

        note = ""
        if context is not None and not sources:
            if web_sources:
                note = STEP_WEB_ONLY_NOTE
            elif not context.allowed(target.skill):
                note = no_docs_note
            else:
                note = STEP_NO_VALID_CITATION_NOTE
        steps.append(LearningStep(
            order=order, skill=target.skill, level=target.level, evidence=target.evidence,
            reason=reason, actions=tuple(actions), estimated_weeks=step_draft.estimated_weeks,
            resource_ids=tuple(valid_ids + web_ids), sources=sources,
            alternatives=target.alternatives, note=note,
            stage=target.stage, reinforce=target.reinforce, web_sources=web_sources,
        ))
    stages, goal_urls = _assemble_stages(steps, draft)
    return _Assembled(
        steps, summary, dropped_citations, cross_skill_citations, removed_urls + goal_urls,
        dropped_skills, stages,
    )


def _assemble_stages(
    steps: Sequence[LearningStep], draft: LearningPathDraft
) -> tuple[list[LearningStage], int]:
    """Giai đoạn có ít nhất một bước (giai đoạn rỗng không hiện), theo thứ tự 1 → 3.

    Tổng số tuần cộng từ các bước có ước tính. Mục tiêu lấy từ mô hình (đã xóa URL); giai đoạn mô
    hình không viết mục tiêu thì dùng câu mẫu. Trả về (giai đoạn, số URL đã xóa).
    """
    goals: dict[int, str] = {}
    removed = 0
    for item in draft.stage_goals:
        goal, n = _strip_urls(item.goal)
        removed += n
        if goal and item.stage not in goals:
            goals[item.stage] = goal
    stages: list[LearningStage] = []
    for number, title in STAGE_TITLES.items():
        members = [step for step in steps if step.stage == number]
        if not members:
            continue
        weeks = [step.estimated_weeks for step in members if step.estimated_weeks is not None]
        skills = tuple(step.skill for step in members)
        goal = goals.get(number)
        stages.append(LearningStage(
            number=number, title=title,
            goal=goal or STAGE_GOAL_FALLBACK.format(skills=", ".join(skills)),
            total_weeks=sum(weeks) if weeks else None, skills=skills,
            goal_from_model=goal is not None,
        ))
    return stages, removed


def _unique_sources(
    steps: Iterable[LearningStep], web: bool = False
) -> tuple[dict[str, str], ...]:
    """Nguồn đã trích, không trùng url: học liệu kho (mặc định) hoặc kết quả web (`web=True`)."""
    seen: set[str] = set()
    sources: list[dict[str, str]] = []
    for step in steps:
        for source in (step.web_sources if web else step.sources):
            if source["url"] not in seen:
                seen.add(source["url"])
                sources.append(source)
    return tuple(sources)


# ---------------------------------------------------------------- tìm kiếm web (việc A)

def _has_web_sources(steps: Iterable[LearningStep]) -> bool:
    return any(step.web_sources for step in steps)


def _search_web(
    targets: Sequence[LearningTarget],
    position: str,
    context: _Context,
    web_search: WebSearcher,
    metadata: dict[str, Any],
) -> str:
    """Tìm trên web cho kỹ năng kho không có học liệu, theo thứ tự bước, tối đa
    config.WEB_SEARCH_MAX_SKILLS kỹ năng, mỗi kỹ năng config.WEB_SEARCH_RESULTS_PER_SKILL kết quả.

    Câu truy vấn chỉ gồm tên kỹ năng và tên vị trí (web_search.build_query). Lỗi đầu tiên (mạng, hạn
    mức) thì dừng tìm tiếp và trả ghi chú WEB_SEARCH_FAILED_NOTE; lộ trình vẫn lập bình thường.
    Ghi số liệu vào `metadata`; trả về ghi chú hiển thị (rỗng nếu không có gì cần nói).
    """
    missing = [t.skill for t in targets if not context.by_skill.get(t.skill)]
    to_search = missing[: max(0, config.WEB_SEARCH_MAX_SKILLS)]
    searched = 0
    failed = ""
    for skill in to_search:
        try:
            hits = list(web_search(build_query(skill, position), config.WEB_SEARCH_RESULTS_PER_SKILL))
        except Exception as exc:  # lỗi mạng/hạn mức/cấu hình: bỏ qua phần tìm web
            failed = type(exc).__name__
            break
        searched += 1
        for hit in hits[: config.WEB_SEARCH_RESULTS_PER_SKILL]:
            context.add_web(skill, hit)
    metadata["n_web_candidate_skills"] = len(missing)
    metadata["n_web_searched_skills"] = searched
    metadata["n_web_hits"] = len(context.web)
    metadata["web_search_failed"] = failed
    notes = []
    if failed:
        notes.append(WEB_SEARCH_FAILED_NOTE)
    elif len(missing) > len(to_search):
        notes.append(WEB_SEARCH_LIMIT_NOTE.format(n=len(to_search)))
    return " ".join(notes)


# ---------------------------------------------------------------- hàm chính

def build_learning_path(
    gap_report: GapReport,
    position: str,
    use_rag: bool = True,
    level: str | Sequence[str] | None = None,
    language: str | Sequence[str] | None = None,
    prerequisites: Mapping[str, Iterable[str]] | None = None,
    docs_per_skill: int | None = None,
    collection: Any = None,
    confirmed_skills: Iterable[str] = (),
    taxonomy: SkillTaxonomy | None = None,
    custom_position: bool = False,
    reinforce_skills: Iterable[str] = (),
    web_search: WebSearcher | None = None,
) -> LearningPath:
    """Lập lộ trình học cho các kỹ năng còn thiếu trong `gap_report` (xem docstring module).

    `position` là mã vị trí (backend, data_analyst, ...) dùng để lọc học liệu. `level`,
    `language` lọc thêm theo siêu dữ liệu học liệu. Không có kỹ năng nào cần học thì trả lộ
    trình rỗng và không gọi mô hình. `confirmed_skills`: kỹ năng người dùng tự xác nhận là có,
    bị loại khỏi lộ trình; `taxonomy` dùng để chuẩn hóa tên các kỹ năng này. Kho chưa nạp
    thì store.KnowledgeBaseError được báo lên, không âm thầm chuyển sang chế độ không RAG.
    `custom_position=True`: `position` là tên vị trí khác (xem docstring module).
    `reinforce_skills`: kỹ năng người dùng tích "Đưa vào lộ trình học" sau phỏng vấn thử; vào giai
    đoạn 2 kể cả khi CV có minh chứng hay đã được xác nhận. Mặc định rỗng: chọn kỹ năng như cũ.
    `web_search`: hàm tìm kiếm web (rag/web_search.configured_searcher) dùng cho kỹ năng kho không có
    học liệu, chỉ khi use_rag=True. Mặc định None: tắt (evaluation/ không truyền, nên số đo Chương 3
    không bị ảnh hưởng). Lỗi tìm kiếm không làm hỏng lộ trình (xem docstring module).
    """
    if not position or not position.strip():
        raise ValueError("Thiếu mã vị trí")
    k = config.LEARNING_PATH_DOCS_PER_SKILL if docs_per_skill is None else docs_per_skill
    metadata: dict[str, Any] = {
        "prompt_version": PROMPT_VERSION,
        **llm.model_metadata(),
        "use_rag": use_rag,
        "docs_per_skill": k if use_rag else 0,
        "level": level,
        "language": language,
        "web_search": bool(use_rag and web_search is not None),
    }
    if custom_position:
        metadata["custom_position"] = True

    confirmed = normalize_confirmed_skills(confirmed_skills, taxonomy)
    reinforce = normalize_confirmed_skills(reinforce_skills, taxonomy)
    targets = select_targets(gap_report, prerequisites, confirmed, reinforce)
    kept = {target.skill for target in targets}
    skipped = tuple(
        target.skill for target in select_targets(gap_report) if target.skill not in kept
    ) if confirmed else ()
    reinforced = tuple(target.skill for target in targets if target.reinforce)
    reinforced_keys = {match_key(skill) for skill in reinforced}
    metadata["n_confirmed_skills"] = len(confirmed)
    metadata["n_skipped_confirmed"] = len(skipped)
    metadata["n_reinforce_skills"] = len(reinforce)
    metadata["n_reinforced"] = len(reinforced)
    metadata["reinforce_not_in_jd"] = [s for s in reinforce if match_key(s) not in reinforced_keys]
    metadata["n_targets"] = len(targets)
    if not targets:
        if not gap_report.items:
            message = NO_REQUIREMENTS_MESSAGE
        else:
            message = ALL_CONFIRMED_MESSAGE if skipped else NOTHING_TO_LEARN_MESSAGE
        return LearningPath(
            position=position, use_rag=use_rag, message=message, skipped_confirmed=skipped,
            reinforced=reinforced, metadata=metadata,
        )

    context = _retrieve(
        targets, position, level, language, k, collection,
        custom_position=custom_position, taxonomy=taxonomy,
    ) if use_rag else None
    web_note = ""
    if context is not None and web_search is not None:
        web_note = _search_web(targets, position, context, web_search, metadata)
    draft = llm.invoke_structured(
        build_prompt(position, targets, context), LearningPathDraft, CACHE_NAMESPACE
    )
    assembled = _assemble(
        targets, draft, context,
        no_docs_note=STEP_NO_KB_DOCS_NOTE if custom_position else STEP_NO_DOCS_NOTE,
    )

    metadata["n_stages"] = len(assembled.stages)
    metadata["n_stage_goals_fallback"] = sum(not stage.goal_from_model for stage in assembled.stages)
    if context is None:
        message = NO_RAG_MESSAGE
    elif not context.docs:
        message = NO_DOCS_WEB_MESSAGE if _has_web_sources(assembled.steps) else NO_DOCS_MESSAGE
    else:
        message = ""
    return LearningPath(
        position=position,
        use_rag=use_rag,
        steps=tuple(assembled.steps),
        summary=assembled.summary,
        message=message,
        sources=_unique_sources(assembled.steps),
        retrieved_sources=tuple(doc.as_source() for doc in context.docs.values()) if context else (),
        web_sources=_unique_sources(assembled.steps, web=True),
        retrieved_web_sources=tuple(hit.as_source() for hit in context.web.values()) if context else (),
        web_search_note=web_note,
        dropped_citations=tuple(assembled.dropped_citations),
        cross_skill_citations=tuple(assembled.cross_skill_citations),
        removed_text_urls=assembled.removed_text_urls,
        dropped_skills=tuple(assembled.dropped_skills),
        skipped_confirmed=skipped,
        stages=tuple(assembled.stages),
        reinforced=reinforced,
        metadata=metadata,
    )
