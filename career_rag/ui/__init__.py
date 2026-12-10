"""Phần hỗ trợ giao diện Streamlit (app.py), tách khỏi app để test được không cần Streamlit.

- display.py: hàm thuần biến kết quả (GapReport, LearningPath, ...) thành chuỗi/bảng tiếng Việt.
- service.py: nạp tài nguyên dùng chung (danh mục kỹ năng, kho học liệu), chạy phân tích có
  đường lui sang bộ luật, liệt kê JD mẫu của tập phát triển.

Không module nào ở đây import streamlit; app.py là lớp mỏng gọi vào đây.
"""
