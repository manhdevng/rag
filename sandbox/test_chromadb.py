"""Thử ChromaDB: tạo collection tạm, thêm vector giả, truy vấn lại."""
import chromadb

client = chromadb.EphemeralClient()
collection = client.get_or_create_collection("sandbox_test")

collection.add(
    ids=["1", "2"],
    embeddings=[[0.1, 0.2, 0.3], [0.9, 0.8, 0.7]],
    documents=["tai lieu mot", "tai lieu hai"],
)

result = collection.query(query_embeddings=[[0.1, 0.2, 0.3]], n_results=1)
print("Ket qua truy van:", result["documents"])
assert result["documents"][0][0] == "tai lieu mot"
print("ChromaDB: OK")
