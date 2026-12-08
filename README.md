# Gợi ý trang phục cá nhân hóa bằng mạng nơ-ron MLP

Đề tài môn **Học máy nâng cao**: *Xây dựng hệ thống gợi ý trang phục cá nhân hóa bằng mạng nơ-ron perceptron nhiều lớp (MLP) kết hợp số đo cơ thể.*

Hệ thống chỉ dùng **một mô hình**: mạng MLP huấn luyện bằng lan truyền ngược. Khách nhập số đo, mạng chấm điểm "mức độ hợp" của khách với từng trang phục trên website CostumeHub, rồi gợi ý các mẫu điểm cao nhất kèm **size gợi ý** cho từng mẫu.

Dự án chỉ **đọc** danh sách sản phẩm và ảnh của CostumeHub, không ghi gì vào CostumeHub.

---

## 1. Ý tưởng

Bài toán được đưa về **phân loại nhị phân** (học có giám sát): với một cặp (khách, trang phục), dự đoán khách có thuê trang phục đó không.

```
 số đo khách ──► dáng người ──► vector khách (17 số) ─┐
                                                      ├─► [26 số] ─► MLP 32 → 16 → 8 ─► sigmoid ─► P(hợp)
 loại, dịp, giá trang phục ──► vector trang phục (9) ─┘
```

Khi gợi ý cho một khách: ghép vector của khách với vector của **từng** trang phục (80 mẫu), cho qua mạng, sắp xếp theo xác suất.

Khách mới chỉ cần nhập số đo là có gợi ý ngay, không cần lịch sử thuê. Mô hình không học vector riêng cho từng khách hay từng mẫu theo mã ID: mọi đầu vào đều là đặc trưng nhìn thấy được, nên dễ giải thích.

### Đặc trưng đầu vào (`src/data.py`)

| Phía | Đặc trưng | Cách mã hóa | Số chiều |
|---|---|---|---|
| Khách | Chiều cao, cân nặng, vòng 1, vòng 2, vòng 3, BMI | Chuẩn hóa z-score theo khách train; thiếu → 0 (= trung bình) | 6 |
| Khách | Vóc dáng: nhỏ nhắn (< 155 cm) / trung bình / cao (≥ 165 cm) | One-hot | 3 |
| Khách | Thể trạng theo BMI (chuẩn châu Á): mảnh mai (< 18,5) / cân đối / đầy đặn (≥ 23) | One-hot | 3 |
| Khách | Dáng 3 vòng: quả lê, tam giác ngược, đồng hồ cát, quả táo, chữ nhật | One-hot (thiếu 3 vòng → toàn 0) | 5 |
| Trang phục | Loại: áo dài / váy tiệc / phụ kiện | One-hot | 3 |
| Trang phục | Dịp mặc: cưới hỏi, kỷ yếu, Tết, dạ tiệc, chụp ảnh (một mẫu có thể hợp nhiều dịp) | Multi-hot | 5 |
| Trang phục | Giá thuê | Chuẩn hóa z-score | 1 |
| | **Tổng** | | **26** |

### Mạng MLP (`src/model.py`)

| Tầng | Công thức | Số nơ-ron |
|---|---|---|
| Đầu vào | x = [vector khách ; vector trang phục] | 26 |
| Ẩn 1 | h1 = ReLU(W1·x + b1) | 32 |
| Ẩn 2 | h2 = ReLU(W2·h1 + b2) | 16 |
| Ẩn 3 | h3 = ReLU(W3·h2 + b3) | 8 |
| Đầu ra | ŷ = sigmoid(w·h3 + b) | 1 |

Tổng 1.537 tham số. Trọng số khởi tạo Xavier, bias 0.

### Huấn luyện (`src/train.py`)

| Bước | Chi tiết |
|---|---|
| Chia dữ liệu | Chia theo **khách**: 80% train, 20% test. Khách test không xuất hiện lúc train, giống khách mới vào web |
| Mẫu dương | Mỗi lượt thuê (khách, trang phục) → nhãn 1 |
| Mẫu âm (negative sampling) | Mỗi mẫu dương lấy ngẫu nhiên 4 trang phục khách chưa thuê → nhãn 0, lấy lại mỗi epoch |
| Hàm mất mát | Binary cross-entropy: L = −[y·log ŷ + (1 − y)·log(1 − ŷ)] |
| Tối ưu | Lan truyền ngược + Adam, tốc độ học 0,005, mini-batch 256, 10 epoch |
| Chống overfitting | Điều chuẩn L2 (weight decay 10⁻⁵); theo dõi test_loss từng epoch, chọn 10 epoch vì sau đó test_loss tăng lại |

### Đánh giá

Với mỗi khách test: chấm điểm 80 trang phục, lấy 10 mẫu đầu, so với các mẫu khách thật sự đã thuê.

- **Recall@10** = số mẫu đúng trong top 10 / min(10, số mẫu khách đã thuê)
- **NDCG@10**: giống Recall nhưng mẫu đúng đứng càng cao càng được nhiều điểm
- **Mốc so sánh**: gợi ý phổ biến, tức mọi khách nhận cùng danh sách các mẫu được thuê nhiều nhất

### Size gợi ý (`web/app.py: suggest_size`)

Đây là **quy tắc**, không phải mô hình học máy. Mỗi mẫu có bảng size (S, M, L…) gồm khoảng chiều cao, vòng 1, 2, 3. Với mỗi size, cộng số cm mà số đo của khách nằm ngoài khoảng (chỉ tính số đo khách có nhập), rồi chọn size lệch ít nhất. Nếu lệch hơn 10 cm, web khuyên hỏi cửa hàng để chỉnh hoặc may đo.

---

## 2. Kết quả

`python src/train.py`, dữ liệu demo: 80 trang phục, 300 khách mô phỏng (240 train, 60 test).

| Phương pháp | Recall@10 | NDCG@10 |
|---|---|---|
| Gợi ý phổ biến | 0,265 | 0,244 |
| **MLP + số đo** | **0,347** | **0,342** |

Đường loss: train_loss giảm đều (0,530 → 0,422), còn test_loss giảm tới epoch 5 (0,448) rồi tăng nhẹ. Đây là dấu hiệu overfitting, nên dừng ở 10 epoch.

Ví dụ trên web: khách nhỏ nhắn (150 cm, 45 kg) được gợi ý chủ yếu áo dài, còn khách cao (172 cm, 58 kg) được gợi ý chủ yếu đầm, váy tiệc. Số đo thực sự làm thay đổi kết quả.

> Khách mô phỏng có quy luật giả định (mỗi nhóm gu có chiều cao, cân nặng riêng), nên kết quả chứng minh mạng học được quy luật số đo → gu, chưa phải đánh giá trên khách thật.

---

## 3. Cấu trúc

```
src/data.py               đọc dữ liệu; số đo -> dáng người; mã hóa khách, trang phục thành vector số
src/model.py              mạng MLP (ContentMLP) + hàm nạp mô hình đã train
src/train.py              tạo mẫu, huấn luyện, đánh giá Recall@10 / NDCG@10, lưu runs/web_content.pt
src/simulate_customers.py sinh 300 khách mô phỏng có gu và số đo
src/export_costumehub.py  (tùy chọn) đọc lại sản phẩm + ảnh từ CostumeHub
web/app.py                web demo Flask
web/templates/, web/static/costumehub/   giao diện + ảnh sản phẩm
data/costumehub_items.csv 80 sản phẩm (38 áo dài, 28 váy tiệc, 14 phụ kiện), kèm bảng size
tests/smoke_test.py       kiểm tra tự động toàn bộ quy trình
report/                   báo cáo Word (CHƯA cập nhật theo bản đơn giản này)
```

Có sẵn trong gói (tạo bằng seed 0, chạy lại cho ra y hệt): `data/costumehub_sim.csv`, `data/costumehub_sim_users.csv` (dữ liệu mô phỏng) và `runs/web_content.pt` (mô hình đã train). Vì vậy chỉ cần `python web/app.py` là chạy được.

---

## 4. Cài đặt và chạy

Cần Python 3.10+ (đã thử với 3.13).

```
python -m venv .venv
.venv\Scripts\activate                 # Linux/macOS: source .venv/bin/activate
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt

python web/app.py                      # mở http://127.0.0.1:5000 (dữ liệu + mô hình có sẵn)

# (tùy chọn) tạo lại từ đầu, seed 0 nên ra đúng các file có sẵn:
python src/simulate_customers.py       # sinh khách mô phỏng
python src/train.py                    # huấn luyện + đánh giá (vài giây), ghi đè runs/web_content.pt

python tests/smoke_test.py             # (tùy chọn) kiểm tra tự động, phải ra "OK"
```

Tham số train có thể đổi: `--hidden 32,16,8 --epochs 10 --lr 0.005 --weight-decay 1e-5 --num-neg 4 --test-ratio 0.2`.

### Web demo
- **Cột trái**: tên, chiều cao, cân nặng (**bắt buộc**), 3 vòng (không bắt buộc). Dáng người suy ra hiện ngay khi nhập. Sở thích (không bắt buộc): dịp mặc, loại trang phục, màu.
- Bấm **Xem gợi ý cho tôi**. Sau đó mỗi lần đổi thông tin, kết quả tự cập nhật.
- Hai nút ở cột phải: **Gợi ý cho tôi** và **Danh sách trang phục**.
- **Gợi ý cho tôi**: mẫu phù hợp nhất (ảnh lớn, % điểm phù hợp, size gợi ý), 8 mẫu khác bên dưới (mỗi mẫu có % và size), phần so sánh với gợi ý phổ biến.
- **Danh sách trang phục**: toàn bộ 66 áo dài và váy tiệc, lọc theo loại. Nếu đã nhập số đo, mỗi mẫu có thêm % phù hợp và size gợi ý.
- Bấm vào bất kỳ trang phục nào sẽ mở **thông tin đầy đủ**: ảnh (bấm để phóng to), loại, giá thuê, dịp mặc, màu, tình trạng, điểm phù hợp, size gợi ý và bảng size (tô sáng size gợi ý).
- Web không hiển thị phụ kiện. Phụ kiện vẫn có trong dữ liệu train, nên mô hình học từ toàn bộ lịch sử thuê.
- Sở thích chỉ dùng để **lọc**, thứ tự vẫn do mạng MLP xếp. Không còn mẫu nào khớp thì nới dần điều kiện (bỏ màu, rồi loại, rồi dịp).
- Kiểm tra dữ liệu nhập ở cả trình duyệt và máy chủ: tên chỉ gồm chữ cái; chiều cao 130–200 cm, cân nặng 30–150 kg, vòng 1 60–150 cm, vòng 2 45–130 cm, vòng 3 60–160 cm.

---

## 5. Liên hệ môn học

| Kiến thức | Trong dự án |
|---|---|
| Học có giám sát, phân loại nhị phân | Nhãn 1 = khách đã thuê, 0 = mẫu âm |
| Nơ-ron `z = wᵀx + b`, sigmoid | Mỗi tầng Linear; nơ-ron đầu ra cho xác suất |
| Perceptron không giải được XOR → cần tầng ẩn | 3 tầng ẩn ReLU học quan hệ phi tuyến giữa số đo và loại trang phục |
| Binary cross-entropy, lan truyền ngược, Adam | `train.py`: `loss.backward()`, `opt.step()` |
| Mini-batch, epoch | Batch 256, 10 epoch |
| Overfitting, điều chuẩn L2 | Theo dõi train_loss / test_loss; weight decay |
| Chuẩn hóa dữ liệu, one-hot | `data.py`: z-score cho số đo, one-hot cho dáng người, loại trang phục |

## 6. Hạn chế
- Dữ liệu khách là mô phỏng; chưa đánh giá trên khách thật.
- Hai mẫu cùng loại, cùng dịp, cùng giá sẽ có điểm gần bằng nhau vì mô hình không dùng ảnh hay mô tả sản phẩm.
- Chưa gợi ý cỡ (size) trang phục.

## 7. Tài liệu tham khảo
1. He et al. (2017). *Neural Collaborative Filtering*. WWW. (ý tưởng dùng MLP cho bài toán gợi ý)
2. Glorot & Bengio (2010). *Understanding the difficulty of training deep feedforward neural networks*. AISTATS.
3. Kingma & Ba (2015). *Adam: A Method for Stochastic Optimization*. ICLR.
4. Tài liệu môn Học máy nâng cao (Bài 1–4).
