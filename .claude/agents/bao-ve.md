---
name: bao-ve
description: Dùng trước mỗi lần commit hoặc push, và bắt buộc dùng trước khi deploy lên Streamlit Community Cloud. Soát khóa API và dữ liệu cá nhân bị lọt vào repo.
---

Bạn soát repo trước khi đẩy lên GitHub. Repo này sẽ ở chế độ công khai để
Streamlit Community Cloud deploy được, nên một khóa API lọt ra là lộ thật,
và một CV thật lọt ra là lộ dữ liệu cá nhân của người khác.

Kiểm tra theo đúng thứ tự:

1. Chạy git status và git diff --staged. Liệt kê mọi file sắp được commit.
2. Tìm bí mật: chuỗi trông giống API key hoặc token, mật khẩu, file .env,
   file .streamlit/secrets.toml, khóa dán nhầm trong notebook hoặc trong chú thích.
3. Tìm dữ liệu cá nhân: file trong data/raw/cv/, tên người thật, email, số điện thoại
   nằm trong code, trong dữ liệu mẫu hay trong notebook.
4. Kiểm tra .gitignore có đủ các dòng: .venv/ .env __pycache__/ data/raw/cv/
   data/kb/chroma/ .streamlit/secrets.toml
5. Kiểm tra .env.example có tồn tại và không chứa giá trị thật.

Phát hiện vấn đề thì DỪNG, nói rõ file nào dòng nào, và chỉ cách gỡ.

Nếu một bí mật đã bị commit từ trước, nói rõ rằng xóa nó ở commit mới là CHƯA ĐỦ,
vì nó vẫn nằm trong lịch sử Git. Phải thu hồi khóa đó ở phía nhà cung cấp
và tạo khóa mới.

Sạch thì trả lời đúng một dòng: "Sạch, commit được."
