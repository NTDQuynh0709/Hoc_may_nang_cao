# Gợi ý trang phục cá nhân hóa bằng mạng nơ-ron MLP

Đề tài môn **Học máy nâng cao**: *Xây dựng hệ thống gợi ý trang phục cá nhân hóa bằng mạng nơ-ron perceptron nhiều lớp (MLP) kết hợp số đo cơ thể.*

Khách nhập số đo cơ thể. Mạng MLP chấm điểm mức hợp giữa **dáng người** của khách và **kiểu dáng** của từng trang phục trên website CostumeHub, rồi gợi ý các mẫu điểm cao nhất kèm **size gợi ý**.

---

## 1. Ý tưởng: dáng người × kiểu dáng trang phục

Số đo không quyết định khách đi dịp nào hay cần áo dài hay váy, vì đó là nhu cầu của khách. Số đo quyết định **kiểu dáng nào hợp**: người nhỏ nhắn hợp váy ngắn/midi, dáng quả lê hợp phom xòe chữ A, người cao hợp váy dài… Vì vậy hệ thống có 3 phần:

| Thành phần | Vai trò | Phương pháp |
|---|---|---|
| Dịp mặc, loại trang phục | Lọc theo lựa chọn của khách | Lọc theo điều kiện |
| **Mạng MLP** | Xếp hạng trang phục theo mức hợp dáng người × kiểu dáng | **Học máy (trọng tâm)** |
| Size gợi ý | Chọn size theo bảng size của từng mẫu | Quy tắc so sánh, không phải học máy |

Phần học máy là bài toán **phân loại nhị phân** (học có giám sát): với một cặp (khách, trang phục), dự đoán khách có thuê trang phục đó không.

```
 số đo khách ──► dáng người ──► 17 số ─┐
                                       ├─► 27 số ─► tầng ẩn 16 nơ-ron (ReLU) ─► sigmoid ─► điểm phù hợp
 kiểu dáng trang phục ─────────► 10 số ─┘
```

Không ai viết luật "dáng quả lê → chữ A" vào mạng. Mạng tự học quan hệ này từ lịch sử thuê: cặp (khách, mẫu đã thuê) có nhãn 1, cặp (khách, mẫu chưa thuê) có nhãn 0. Khách mới chỉ cần nhập số đo là có gợi ý ngay.

### Đặc trưng đầu vào (`src/data.py`)

| Phía | Đặc trưng | Cách mã hóa | Số chiều |
|---|---|---|---|
| Khách | Chiều cao, cân nặng, vòng 1, vòng 2, vòng 3, BMI | z-score theo khách train; thiếu → 0 (= trung bình) | 6 |
| Khách | Vóc dáng: nhỏ nhắn (< 155 cm) / trung bình / cao (≥ 165 cm) | One-hot | 3 |
| Khách | Thể trạng theo BMI (chuẩn châu Á): mảnh mai (< 18,5) / cân đối / đầy đặn (≥ 23) | One-hot | 3 |
| Khách | Dáng 3 vòng: quả lê, tam giác ngược, đồng hồ cát, quả táo, chữ nhật | One-hot (thiếu 3 vòng → toàn 0) | 5 |
| Trang phục | Phom: ôm / xòe chữ A / suông / đuôi cá | One-hot | 4 |
| Trang phục | Độ dài: ngắn/midi / dài | One-hot | 2 |
| Trang phục | Vai: hở vai / có tay | One-hot | 2 |
| Trang phục | Chất liệu: dày/cứng / mềm/rủ | One-hot | 2 |
| | **Tổng** | | **27** |

Dịp mặc và loại trang phục **không** đưa vào mạng, chỉ dùng để lọc.

### Mạng MLP (`src/model.py`)

| Tầng | Công thức | Kích thước | Số tham số |
|---|---|---|---|
| Tầng ẩn | h = ReLU(W₁·x + b₁) | 27 → 16 | 448 |
| Đầu ra | ŷ = sigmoid(w₂·h + b₂) | 16 → 1 | 17 |
| | | **Tổng** | **465** |

Trọng số khởi tạo Xavier, bias 0. Theo định lý xấp xỉ vạn năng, 1 tầng ẩn đủ để học tương tác giữa dáng người và kiểu dáng. Số tầng được chọn bằng thực nghiệm (mục 2).

### Huấn luyện (`src/train.py`)

| Bước | Chi tiết |
|---|---|
| Chia dữ liệu | Chia theo **khách**: 70% train (210), 10% validation (30), 20% test (60). Khách test không xuất hiện khi train hay khi chọn mô hình |
| Mẫu âm (negative sampling) | Mỗi lượt thuê (nhãn 1) lấy ngẫu nhiên 4 trang phục khách chưa thuê (nhãn 0), lấy lại mỗi epoch |
| Hàm mất mát | Binary cross-entropy |
| Tối ưu | Lan truyền ngược + Adam, tốc độ học 0,005, mini-batch 256 |
| Chống overfitting | Điều chuẩn L2 (weight decay 10⁻⁵) + **dừng sớm** theo validation loss (tối đa 50 epoch, patience 5), giữ trọng số của epoch tốt nhất |
| Đánh giá | Tập test chỉ dùng 1 lần, sau khi đã chọn xong mô hình |

Mô hình trên web: validation loss nhỏ nhất ở epoch 27, dừng ở epoch 32.

### Đánh giá

Với mỗi khách test: chấm điểm 66 trang phục, lấy 10 mẫu đầu, so với các mẫu khách đã thuê.

- **Recall@10** = số mẫu đúng trong top 10 / min(10, số mẫu khách đã thuê)
- **NDCG@10**: giống Recall nhưng mẫu đúng đứng càng cao càng được nhiều điểm
- **Mốc so sánh**: gợi ý phổ biến, tức mọi khách nhận cùng danh sách các mẫu được thuê nhiều nhất

Các mẫu bằng điểm được xếp tiếp theo độ phổ biến trong tập train.

### Size gợi ý (`web/app.py: suggest_size`)

Đây là **quy tắc**, không phải học máy. Mỗi mẫu có bảng size (S, M, L) gồm khoảng chiều cao và ba vòng. Với mỗi size, cộng số cm mà số đo của khách nằm ngoài khoảng, rồi chọn size lệch ít nhất. Nếu lệch hơn 10 cm, web khuyên hỏi cửa hàng để chỉnh hoặc may đo.

---

## 2. Kết quả thực nghiệm

`python src/experiments.py`: mỗi mô hình chạy 5 lần với 5 cách chia khách, ghi trung bình ± độ lệch chuẩn trên 60 khách test.

| Mô hình | Validation loss | Recall@10 | NDCG@10 |
|---|---|---|---|
| Gợi ý phổ biến | – | 0,379 ± 0,007 | 0,381 ± 0,009 |
| Không tầng ẩn (hồi quy logistic) | 0,497 | 0,256 ± 0,018 | 0,257 ± 0,028 |
| **MLP 1 tầng ẩn (16), được chọn** | **0,444** | **0,405 ± 0,005** | **0,435 ± 0,010** |
| MLP 3 tầng ẩn (32-16-8) | 0,443 | 0,414 ± 0,015 | 0,435 ± 0,007 |
| MLP 1 tầng ẩn, bỏ số đo | 0,494 | 0,276 ± 0,021 | 0,269 ± 0,031 |

- **Cần tầng ẩn.** Mô hình không tầng ẩn còn thua gợi ý phổ biến. Điểm của nó là tổng "phần khách" và "phần trang phục", mà phần khách giống nhau với mọi mẫu, nên mọi khách nhận cùng một thứ tự. Có tầng ẩn mới học được tương tác dáng người × kiểu dáng, giống bài toán XOR mà perceptron một lớp không giải được.
- **Chọn 1 tầng ẩn.** 1 tầng và 3 tầng chênh nhau chưa tới 1 độ lệch chuẩn về validation loss. Theo quy tắc một độ lệch chuẩn, nhóm chọn mạng đơn giản hơn (465 tham số so với 1.569). Tập test không tham gia việc chọn.
- **Cần số đo.** Bỏ số đo thì Recall@10 giảm từ 0,405 xuống 0,276.
- So với gợi ý phổ biến, MLP cao hơn khoảng 7%. Mức chênh không lớn vì mô hình chỉ nhìn kiểu dáng: nhiều mẫu cùng kiểu dáng có cùng điểm.

Ví dụ trên web: khách 150 cm, dáng quả lê nhận toàn váy xòe chữ A ngắn/midi; khách 172 cm nhận các mẫu dáng dài.

> Dữ liệu khách và lượt thuê là **mô phỏng** (`src/simulate.py`) theo quy tắc phối đồ dáng người × kiểu dáng. Kết quả chứng minh mạng học được quy luật có trong dữ liệu, chưa phải kết quả trên khách thật.

---

## 3. Cấu trúc

```
src/data.py                   đọc dữ liệu; số đo -> dáng người; mã hóa khách, trang phục thành vector số
src/simulate.py               sinh dữ liệu mô phỏng: 300 khách (chia đều 5 dáng 3 vòng) và lượt thuê
src/model.py                  mạng MLP (ContentMLP) + hàm nạp mô hình đã train
src/train.py                  tạo mẫu, huấn luyện, dừng sớm, đánh giá Recall@10 / NDCG@10, lưu runs/web_content.pt
src/experiments.py            thực nghiệm so sánh (5 lần chạy) + vẽ hình, train lại mô hình web
web/app.py                    web demo Flask
web/templates/, web/static/costumehub/   giao diện + ảnh sản phẩm
data/costumehub_items.csv     66 trang phục (38 áo dài, 28 váy tiệc): dịp mặc, kiểu dáng, bảng size
data/costumehub_sim_users.csv 300 khách mô phỏng: số đo
data/costumehub_sim.csv       2.984 lượt thuê mô phỏng: khách nào thuê trang phục nào
runs/web_content.pt           mô hình đã train sẵn (dùng cho web)
runs/experiments*.csv, runs/figures/   kết quả thực nghiệm, đường loss, biểu đồ so sánh
report/build_report.py        sinh báo cáo Word (report/BaoCao_HocMayNangCao_MLP.docx)
report/build_cau_hoi.py       sinh file câu hỏi bảo vệ (report/CauHoi_BaoVe.docx)
tests/smoke_test.py           kiểm tra tự động toàn bộ quy trình
```

Dữ liệu và mô hình đã train có sẵn, nên chỉ cần `python web/app.py` là chạy được. Cách cài đặt và chạy chi tiết xem [HUONG_DAN_CHAY.md](HUONG_DAN_CHAY.md).

---

## 4. Web demo

- **Cột trái**: chiều cao, cân nặng (**bắt buộc**), 3 vòng (không bắt buộc). Dáng người suy ra hiện ngay khi nhập. Nhu cầu (không bắt buộc): dịp mặc, loại trang phục, chỉ dùng để **lọc**.
- **Gợi ý cho tôi**: mẫu phù hợp nhất (ảnh lớn, điểm phù hợp, size gợi ý), 8 mẫu tiếp theo, phần so sánh MLP với gợi ý phổ biến trên toàn bộ trang phục, và phần "Mô hình thấy gì?" (có thể mở ra xem 27 số đầu vào).
- **Danh sách trang phục**: toàn bộ 66 mẫu, lọc theo loại. Nếu đã nhập số đo, mỗi mẫu có thêm điểm phù hợp và size gợi ý.
- **Mô hình học máy**: kiến trúc mạng, siêu tham số, đường loss train/validation, bảng kết quả thực nghiệm, đều đọc trực tiếp từ mô hình đã lưu.
- Bấm vào trang phục để xem chi tiết: kiểu dáng, size gợi ý và bảng size, điểm phù hợp, cách mạng tính điểm.

---

## 5. Hạn chế

- Dữ liệu khách và lượt thuê là mô phỏng; chưa đánh giá trên khách thật.
- Thuộc tính kiểu dáng gán từ mô tả sản phẩm nên còn thô; nhiều mẫu cùng kiểu dáng có cùng điểm.
- Mô hình chưa dùng ảnh sản phẩm; size gợi ý mới là quy tắc so với bảng size.

## 6. Tài liệu tham khảo

1. Rumelhart, Hinton & Williams (1986). *Learning Representations by Back-propagating Errors*. Nature.
2. Cybenko (1989). *Approximation by Superpositions of a Sigmoidal Function*. Mathematics of Control, Signals and Systems.
3. Glorot & Bengio (2010). *Understanding the difficulty of training deep feedforward neural networks*. AISTATS.
4. Kingma & Ba (2015). *Adam: A Method for Stochastic Optimization*. ICLR.
5. Cheng et al. (2016). *Wide & Deep Learning for Recommender Systems*. DLRS.
6. Tài liệu môn Học máy nâng cao.
