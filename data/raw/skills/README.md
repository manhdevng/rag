# Nguồn dữ liệu khung kỹ năng

Dữ liệu trong thư mục này do `scripts/fetch_skill_sources.py` tải ngày 03/12/2026 và
không sửa sau khi lưu. Mỗi file JSON ghi kèm URL đã gọi và ngày truy cập.

| Thư mục | Nguồn | Giấy phép | Có trong repo |
|---|---|---|---|
| `esco/` | ESCO — European Skills, Competences, Qualifications and Occupations, Ủy ban châu Âu, https://esco.ec.europa.eu | Tái sử dụng có ghi nguồn theo Quyết định 2011/833/EU | Có |
| `onet/` | O*NET OnLine, Bộ Lao động Hoa Kỳ (US DOL/ETA), https://www.onetonline.org | CC BY 4.0 | Có |
| `roadmap_sh/` | roadmap.sh, https://roadmap.sh | Chỉ dùng cá nhân, không được đăng lại | Chỉ `*_links.json`; file lộ trình phải tự tải lại |

## Ghi công

- This project uses the ESCO classification of the European Commission.
- This page includes information from O*NET OnLine by the U.S. Department of Labor,
  Employment and Training Administration (USDOL/ETA). Used under the CC BY 4.0 license.
  O*NET® is a trademark of USDOL/ETA. Dữ liệu O*NET ở đây đã được trích chọn và chỉnh sửa
  (lọc theo nghề, rút gọn trường); USDOL/ETA không xác nhận hay chịu trách nhiệm cho
  phần chỉnh sửa này.
- roadmap.sh chỉ dùng để tham khảo thứ tự kỹ năng tiên quyết; danh mục kỹ năng của dự án
  chỉ giữ tên kỹ năng và link về trang gốc.

## Tải lại

`roadmap_sh/backend.json` và `roadmap_sh/data_analyst.json` không có trong repo. Khi clone
mới, chạy `python scripts/fetch_skill_sources.py --only roadmap_sh` (cần mạng) trước khi
chạy `scripts/make_skill_candidates.py`.
