# Duyệt danh mục kỹ năng (ADR 0001 mục 3.3)

Thư mục này chứa quyết định của sinh viên về danh mục kỹ năng chuẩn. Đặt ở `data/gold/`
vì đây là dữ liệu người quyết định tay; `data/raw/skills/` chỉ chứa dữ liệu tải từ nguồn
và không sửa.

| File | Ai ghi | Nội dung |
|---|---|---|
| `candidates_review.csv` | script ghi cột máy sinh; sinh viên chỉ điền `keep`, `note` | ứng viên từ ESCO, O*NET, roadmap.sh |
| `manual_overrides.csv` | sinh viên | sửa `canonical`, `aliases`, `category`, `prerequisites` của một ứng viên |
| `manual_additions.csv` | sinh viên | kỹ năng thêm tay, bắt buộc có `source_url` |
| `de_xuat_v2_backend.csv` | AI nháp; sinh viên duyệt (cột `duyet`) | đề xuất kỹ năng backend từ JD phát triển 11–20, kèm trích dẫn JD; chỉ để lưu căn cứ, không script nào đọc |
| `de_xuat_v2_digital_mkt.csv` | AI nháp; sinh viên duyệt (cột `duyet`) | như trên cho digital_mkt, từ 9 JD phát triển (11–14, 16–20) |
| `related_skills.csv` | sinh viên | cặp kỹ năng gần, thay thế được cho nhau (`skill_a`, `skill_b`, `note`) |

## Các bước

1. (Chỉ khi cần tải lại nguồn; cần mạng) `python scripts/fetch_skill_sources.py`
2. `python scripts/make_skill_candidates.py`: sinh hoặc cập nhật `candidates_review.csv`,
   giữ nguyên `keep` và `note` đã điền.
3. Điền `keep` = `yes` hoặc `no` cho từng dòng. Có thể ghi lý do vào `note`. Không sửa cột khác
   trong file này, vì lần chạy bước 2 sau sẽ ghi đè các cột đó.
4. Muốn đổi tên chuẩn, alias, nhóm hay tiên quyết thì thêm một dòng vào `manual_overrides.csv`
   (khóa là `canonical_proposed`, áp dụng cho mọi vị trí). Ô trống nghĩa là giữ đề xuất,
   `-` nghĩa là xóa trắng. Hai ứng viên đổi về cùng một `canonical` sẽ được gộp làm một.
5. Kỹ năng không có trong ứng viên thì thêm vào `manual_additions.csv` kèm `source_url`.
6. `python scripts/build_skill_taxonomy.py` sinh `data/processed/skill_taxonomy.csv`.
   Có lỗi thì script không ghi file và in rõ dòng cần sửa. Trước khi chốt thì chạy thêm
   `--strict` để coi dòng chưa duyệt là lỗi.
7. `python -m evaluation.check_gold` để kiểm tra nhãn vàng theo danh mục mới.
8. Điền `related_skills.csv`: mỗi dòng một cặp kỹ năng gần, ví dụ `PostgreSQL,MySQL,cùng là
   CSDL quan hệ`. Quan hệ là hai chiều nên mỗi cặp chỉ ghi một lần. Chỉ ghi cặp thay thế
   được thật (đã dùng cái này thì học cái kia nhanh), không ghi chỉ vì cùng nhóm; hai kỹ năng
   phải là tên chuẩn (`canonical`) có trong danh mục và cùng `category`, sai thì bộ đọc
   (`career_rag/matching/related_skills.py`) báo lỗi kèm số dòng. Để file chỉ có tiêu đề
   nghĩa là không xét kỹ năng gần. Bảng này dùng chung cho cả bản phân loại minh chứng
   rule-based và bản LLM, nên sửa bảng thì phải đo lại cả hai.

Cột `aliases_proposed`, `category`, `prerequisites` và tên rút gọn (ví dụ `SEO` thay cho
"conduct search engine optimisation") là gợi ý của script, không phải của nguồn; tên gốc
luôn có ở cột `source_labels`. Cột `source_alt_labels` là từ đồng nghĩa ESCO, chỉ để tham khảo.
