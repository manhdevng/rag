"""Trang chủ Streamlit — khung tối thiểu để xác nhận app chạy được (Cổng 1)."""
import streamlit as st

from career_rag import config

st.set_page_config(page_title="AI hỗ trợ ứng tuyển & phát triển nghề nghiệp", page_icon="🧭")

st.title("AI hỗ trợ ứng tuyển & phát triển nghề nghiệp")
st.caption("Khóa luận tốt nghiệp — Nguyễn Ngọc Mạnh")

st.write(f"Nhà cung cấp mô hình ngôn ngữ hiện tại: `{config.LLM_PROVIDER}`")
st.write(
    "Các tính năng chính (trích CV, so khớp kỹ năng, gợi ý lộ trình, phỏng vấn mô phỏng) "
    "sẽ được thêm dần ở các tuần sau theo roadmap."
)
