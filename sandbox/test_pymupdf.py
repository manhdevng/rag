"""Thử PyMuPDF: tạo một PDF tối thiểu trong bộ nhớ rồi đọc lại text."""
import pymupdf as fitz  # tên gói mới của PyMuPDF; "fitz" đã bị deprecated

doc = fitz.open()
page = doc.new_page()
page.insert_text((72, 72), "Xin chao, day la PDF thu nghiem sandbox.")
pdf_bytes = doc.tobytes()
doc.close()

doc = fitz.open(stream=pdf_bytes, filetype="pdf")
text = doc[0].get_text()
doc.close()

print("Doc duoc:", text.strip())
assert "sandbox" in text.lower()
print("PyMuPDF: OK")
