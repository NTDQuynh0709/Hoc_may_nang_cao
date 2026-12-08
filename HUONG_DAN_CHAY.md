# CostumeHub MLP: hướng dẫn chạy ở máy khác

Hệ thống gợi ý trang phục dùng **một mạng MLP** (`ContentMLP`). Đầu vào là số đo khách (và dáng người suy ra) ghép với loại, dịp, giá của trang phục; mạng có 3 tầng ẩn ReLU 32-16-8 và 1 nơ-ron sigmoid cho xác suất khách hợp với mẫu đó. Chi tiết xem `README.md`.

## 1. Cài đặt
Cần Python 3.10+.
```bash
python -m venv .venv
.venv\Scripts\activate            # Linux/macOS: source .venv/bin/activate
pip install torch --index-url https://download.pytorch.org/whl/cpu   # PyTorch bản CPU cho nhẹ
pip install -r requirements.txt
```

## 2. Chạy web (1 lệnh)
Gói đã có sẵn dữ liệu mô phỏng (`data/costumehub_sim.csv`, `data/costumehub_sim_users.csv`) và mô hình đã huấn luyện (`runs/web_content.pt`, seed 0), nên **không cần sinh dữ liệu hay train lại**:
```bash
python web/app.py                  # mở http://127.0.0.1:5000
```
Windows nếu `python` không có torch: `py -3.14 web/app.py`. Lần nào chạy cũng cùng một mô hình nên cùng số đo thì luôn ra cùng gợi ý.

## 3. (Tùy chọn) Tạo lại dữ liệu và mô hình từ đầu
Chỉ dùng khi muốn trình bày quá trình huấn luyện. Cả hai lệnh dùng seed 0 nên ra đúng các file đang có:
```bash
python src/simulate_customers.py   # sinh 300 khách mô phỏng -> data/costumehub_sim.csv, costumehub_sim_users.csv
python src/train.py                # huấn luyện + đánh giá, ghi đè runs/web_content.pt (vài giây)
```
Lệnh train in ra train_loss / test_loss từng epoch và bảng Recall@10, NDCG@10 so với gợi ý phổ biến (MLP 0,347 so với phổ biến 0,265).

Kiểm tra tự động: `python tests/smoke_test.py` (dòng cuối phải là "OK: mọi kiểm tra đều qua.").

Biến môi trường tùy chọn cho web: `WEB_MODEL` (đường dẫn mô hình, mặc định `runs/web_content.pt`), `PORT` (mặc định 5000).

## 4. Các file chính
| File | Vai trò |
|---|---|
| `src/data.py` | Đọc dữ liệu, số đo → dáng người, mã hóa khách / trang phục thành vector số |
| `src/model.py` | Mạng MLP |
| `src/train.py` | Tạo mẫu dương / âm, huấn luyện, đánh giá, lưu mô hình |
| `src/simulate_customers.py` | Sinh khách mô phỏng có gu và số đo |
| `web/app.py` | Web demo |
| `data/costumehub_sim*.csv`, `runs/web_content.pt` | Dữ liệu mô phỏng và mô hình đã train, có sẵn trong gói |
| `data/costumehub_items.csv` | 80 sản phẩm CostumeHub (38 áo dài, 28 váy tiệc, 14 phụ kiện) kèm bảng size |

Chỉ khi muốn đọc lại sản phẩm + ảnh từ CostumeHub (chạy bằng Docker): `cp .env.example .env` (Windows: `copy`), sửa nếu cần, rồi `python src/export_costumehub.py`.
