# Hướng dẫn chạy

Hệ thống gợi ý trang phục dùng **một mạng MLP 1 tầng ẩn** (27 → 16 → 1). Đầu vào là dáng người của khách (17 số, suy ra từ số đo) ghép với kiểu dáng của trang phục (10 số: phom, độ dài, vai, chất liệu). Chi tiết xem [README.md](README.md).

## 1. Cài đặt

Cần Python 3.10+.

```bash
python -m venv .venv
.venv\Scripts\activate            # Linux/macOS: source .venv/bin/activate
pip install torch --index-url https://download.pytorch.org/whl/cpu   # PyTorch bản CPU cho nhẹ
pip install -r requirements.txt
```

## 2. Chạy web (1 lệnh)

Dữ liệu (`data/`) và mô hình đã huấn luyện (`runs/web_content.pt`) có sẵn, nên **không cần train lại**:

```bash
python web/app.py                  # mở http://127.0.0.1:5000
```

Cùng số đo thì luôn ra cùng gợi ý.

Biến môi trường tùy chọn: `WEB_MODEL` (đường dẫn mô hình, mặc định `runs/web_content.pt`), `PORT` (mặc định 5000).

## 3. (Tùy chọn) Chạy lại từng bước

```bash
python src/simulate.py             # sinh lại dữ liệu mô phỏng (seed 0, ra đúng dữ liệu đang có)
python src/train.py                # huấn luyện 1 lần + đánh giá, ghi đè runs/web_content.pt (vài giây)
python src/experiments.py          # thực nghiệm so sánh 5 lần chạy (vài phút), vẽ hình, train lại mô hình web
python report/build_report.py      # sinh báo cáo Word từ kết quả trên
python report/build_cau_hoi.py     # sinh file câu hỏi bảo vệ
python tests/smoke_test.py         # kiểm tra tự động, dòng cuối phải là "OK: mọi kiểm tra đều qua."
```

`src/train.py` in loss train / validation từng epoch, epoch được chọn và bảng Recall@10, NDCG@10 trên khách test so với gợi ý phổ biến. Tham số có thể đổi:

```bash
python src/train.py --hidden 16 --max-epochs 50 --patience 5 --lr 0.005 --weight-decay 1e-5 --num-neg 4
python src/train.py --hidden 32,16,8      # 3 tầng ẩn
python src/train.py --hidden ""           # không tầng ẩn (hồi quy logistic)
python src/train.py --no-body             # bỏ số đo, để so sánh
```

## 4. Các file chính

| File | Vai trò |
|---|---|
| `src/data.py` | Đọc dữ liệu, số đo → dáng người, mã hóa khách / trang phục thành vector số |
| `src/simulate.py` | Sinh dữ liệu khách và lượt thuê mô phỏng |
| `src/model.py` | Mạng MLP |
| `src/train.py` | Tạo mẫu dương / âm, huấn luyện, dừng sớm, đánh giá, lưu mô hình |
| `src/experiments.py` | Thực nghiệm so sánh, chọn số tầng ẩn theo validation, vẽ hình |
| `web/app.py` | Web demo |
| `data/costumehub_items.csv` | 66 trang phục CostumeHub (38 áo dài, 28 váy tiệc): dịp mặc, kiểu dáng, bảng size |
| `data/costumehub_sim*.csv` | 300 khách mô phỏng và 2.984 lượt thuê |
| `runs/web_content.pt` | Mô hình đã train cho web |
| `runs/experiments_summary.csv`, `runs/figures/` | Kết quả thực nghiệm và hình cho báo cáo |
