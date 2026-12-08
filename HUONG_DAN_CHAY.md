# CostumeHub MLP — Hướng dẫn chạy ở máy khác

Hệ gợi ý trang phục dùng mạng nơ-ron **ContentMLP** (content-based, phân loại hợp/không hợp).

## 1. Yêu cầu
- Python 3.10+ (đã test 3.13)
- Cài thư viện:
```bash
pip install -r requirements.txt
# PyTorch bản CPU cho nhẹ:
pip install torch --index-url https://download.pytorch.org/whl/cpu
```

## 2. Chuẩn bị dữ liệu (chạy 1 lần)
```bash
python src/export_costumehub.py      # đọc danh mục + ảnh sản phẩm
python src/simulate_customers.py     # sinh khách mô phỏng (kèm số đo)
```
> Trong zip đã có sẵn `data/*.csv` và trọng số `runs/web_content.pt`, nên có thể bỏ qua bước này nếu chỉ muốn chạy lại/đánh giá.

## 3. Huấn luyện mô hình ContentMLP
```bash
python src/train_content.py
```
Tham số mặc định (có thể đổi): `--hidden 32,16,8 --epochs 15 --batch-size 256 --lr 0.005 --weight-decay 1e-5 --num-neg 4`.
Kết quả lưu ở `runs/web_content.pt`.

## 4. Chạy web demo (Flask)
```bash
python web/app.py       # mở http://127.0.0.1:5000
```

## 5. Các file chính
| File | Vai trò |
|---|---|
| `src/model.py` | Định nghĩa **ContentMLP** (embedding + lớp ẩn 32-16-8 + sigmoid) |
| `src/train_content.py` | Huấn luyện ContentMLP |
| `src/data.py` | Nạp dữ liệu, tạo đặc trưng khách/mẫu, sinh mẫu âm |
| `src/simulate_customers.py` | Sinh khách mô phỏng |
| `src/export_costumehub.py` | Xuất danh mục + mô hình ra JSON |
| `runs/web_content.pt` | Trọng số đã huấn luyện |
| `data/costumehub_*.csv` | Danh mục & dữ liệu tương tác |

## 6. Bản web chạy thẳng trong trình duyệt
Bản demo đóng gói cho trình duyệt (mô hình viết lại bằng JavaScript, không cần Python/server)
nằm trong file `CostumeHub_web.zip` riêng — chỉ cần mở `index.html`.
