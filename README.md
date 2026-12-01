# Gợi ý trang phục cá nhân hóa bằng mạng nơ-ron MLP

Đề tài môn **Học máy nâng cao**: *Xây dựng hệ thống gợi ý trang phục cá nhân hóa bằng mạng nơ-ron perceptron nhiều lớp (MLP) kết hợp số đo cơ thể.*

Thuật toán chính là **perceptron và mạng MLP huấn luyện bằng lan truyền ngược** (đã học), tổ chức theo mô hình Neural Collaborative Filtering (NCF, He et al. 2017).

Dự án độc lập. Chỉ **đọc** danh sách sản phẩm và ảnh từ website CostumeHub để làm demo, không ghi gì vào CostumeHub.

| Phần | Dữ liệu | Mục đích |
|---|---|---|
| **Thực nghiệm chính** | Rent the Runway: 192.544 lượt thuê thật | So sánh GMF / MLP / NeuMF / bản có số đo với baseline, đánh giá đúng quy trình |
| **Demo** | 80 sản phẩm CostumeHub + 300 khách mô phỏng có số đo | Web: khách nhập số đo, chọn dịp và vài mẫu thích → mô hình gợi ý trang phục + phụ kiện phối cùng |

---

## 1. Thuật toán học máy sử dụng

### Mô hình
| # | Thuật toán | Vai trò | File |
|---|---|---|---|
| 1 | **Lọc cộng tác với phản hồi ngầm** | Dự đoán khách có thuê mẫu i không (phân loại nhị phân), chỉ từ lịch sử thuê | `data.py` |
| 2 | **Embedding** | Vector học được cho mỗi khách và mỗi mẫu, tương đương lớp tuyến tính trên vector one-hot | `model.py` |
| 3 | **GMF** | Tích từng phần tử của 2 embedding → 1 nơ-ron. Tuyến tính, tổng quát hóa Matrix Factorization | `model.py` |
| 4 | **MLP** | Nối 2 embedding → tầng ẩn ReLU 64→32→16→8. Học quan hệ phi tuyến | `model.py` |
| 5 | **NeuMF** | Ghép GMF + MLP → nơ-ron sigmoid | `model.py` |
| 6 | **Pre-training NeuMF** | Khởi tạo từ GMF và MLP đã train | `model.py` |
| 7 | **NeuMF + đặc trưng** (mở rộng) | Nhánh MLP nhận thêm số đo khách (dáng người, chiều cao, cân nặng, vòng ngực, tuổi) và loại trang phục | `model.py` |
| 8 | **Fold-in cho khách mới** | Giữ nguyên mô hình, chỉ học vector của khách mới từ vài mẫu họ chọn bằng BCE + lan truyền ngược | `foldin.py` |
| 8b | **Số đo → dáng người** | Chiều cao, cân nặng, 3 vòng → vóc dáng, thể trạng (BMI), dáng 3 vòng (quả lê, đồng hồ cát…); số đo chuẩn hóa z-score, nhãn dùng embedding, đưa vào nhánh MLP | `data.py: body_profile` |
| 9 | **Gợi ý phối đồ** | Coi như khách đã chọn món chính, fold-in lại, xếp hạng riêng nhóm phụ kiện | `foldin.py` |
| 10 | **Baseline phổ biến** | Mốc so sánh | `train.py` |

### Huấn luyện
| # | Kỹ thuật | Chi tiết |
|---|---|---|
| 11 | Binary cross-entropy | Hàm mất mát |
| 12 | Negative sampling | 4 mẫu âm / 1 mẫu dương, lấy lại mỗi epoch |
| 13 | Lan truyền ngược + Adam | Mini-batch 256 |
| 14 | Khởi tạo Xavier, bias 0 | Tránh ReLU "chết" |
| 15 | Early stopping | Theo NDCG@10 validation, patience 3 |
| 16 | Điều chuẩn L2 | Phạt L2 trên các embedding có trong batch (cộng vào loss) + weight decay cho tầng Linear; chống overfitting |
| 17 | Dò siêu tham số | lr × weight decay, riêng từng mô hình, theo validation |

### Đánh giá
| # | Kỹ thuật | Chi tiết |
|---|---|---|
| 18 | Leave-one-out theo thời gian | Lượt cuối làm test, kế cuối làm validation |
| 19 | HR@10, NDCG@10 | Độ đo xếp hạng top-10 |
| 20 | Sampled và full-ranking | 99 mẫu âm (như bài báo gốc) và toàn bộ mẫu |
| 21 | 3 seed | Trung bình ± độ lệch chuẩn |
| 22 | Ablation | Số tầng ẩn, kích thước embedding, số mẫu âm |
| 23 | Đánh giá fold-in | Giấu 30% khách khỏi lúc train, cho biết số đo + k mẫu đầu, đoán phần còn lại; so sánh có / không số đo |

### Liên hệ môn học
| Bài | Kiến thức | Trong dự án |
|---|---|---|
| 1 | Học có giám sát, ERM, học biểu diễn | Gợi ý = phân loại nhị phân thuê / không thuê; embedding |
| 2 | Nơ-ron `z = wᵀx + b` | Embedding là lớp tuyến tính; đầu ra NeuMF là 1 nơ-ron |
| 3 | Perceptron không giải được XOR | GMF / MLP không tầng ẩn chỉ tuyến tính; ablation `mlp_L0` |
| 4 | MLP, ReLU, sigmoid, BCE, lan truyền ngược | Nhánh MLP; fold-in cũng là lan truyền ngược, chỉ cập nhật vector khách |
| 4 | Mini-batch, early stopping, overfitting | Quy trình huấn luyện, đường cong train/val loss |
| 4 | ReLU ngừng cập nhật, gradient ≈ 0, điều chuẩn L2 | Lỗi thực tế đã gặp và sửa (mục 6) |

---

## 2. Cấu trúc

```
src/data.py               đọc dữ liệu, chia leave-one-out, lấy mẫu âm
src/model.py              GMF, MLP, NeuMF, đặc trưng phụ
src/metrics.py            HR@K, NDCG@K
src/train.py              huấn luyện 1 mô hình
src/run_experiments.py    dò tham số → 3 seed → ablation
src/plots.py, data_stats.py   biểu đồ, thống kê dữ liệu
src/foldin.py             gợi ý cho khách mới + phối đồ, đánh giá fold-in
src/export_costumehub.py  đọc sản phẩm + ảnh từ CostumeHub (chỉ đọc)
src/simulate_customers.py khách mô phỏng có gu và số đo
web/app.py                web demo (Flask)
tests/smoke_test.py       kiểm tra toàn bộ quy trình
report/build_report.py    sinh báo cáo Word
```

---

## 3. Cài đặt

```
python -m venv .venv
.venv\Scripts\activate
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
copy .env.example .env
python tests/smoke_test.py          # khoảng 2 phút, phải ra "OK"
```

## 4. Cách dùng

### 4.1 Thực nghiệm chính (Rent the Runway)
Tải `renttherunway_final_data.json.gz` từ https://cseweb.ucsd.edu/~jmcauley/datasets.html#clothing_fit vào `data/`.
```
python src/data_stats.py      --data rtr --path data/renttherunway_final_data.json.gz --out runs/rtr
python src/run_experiments.py --data rtr --path data/renttherunway_final_data.json.gz
python src/plots.py           --run runs/rtr
```
Kết quả trong `runs/rtr/` (`summary.csv`, `figures/`). Chạy toàn bộ mất khoảng 2–3 giờ trên CPU.

### 4.2 Web demo
```
# 80 sản phẩm + ảnh CostumeHub đã có sẵn trong repo (data/costumehub_items.csv, web/static/costumehub/).
# Chỉ khi muốn đọc lại từ CostumeHub (cần CostumeHub chạy bằng Docker): python src/export_costumehub.py
python src/simulate_customers.py     # 300 khách mô phỏng thuộc 7 nhóm gu, có chiều cao, cân nặng, 3 vòng
python src/train.py --data costumehub --path data/costumehub_sim.csv --model neumf_f --min-interactions 2 --full --epochs 10 --lr 0.005 --weight-decay 1e-5 --save runs/web.pt
python web/app.py                    # mở http://127.0.0.1:5000 (giao diện theo màu CostumeHub)
```
Giao diện hai cột: **trái** nhập số đo và sở thích; **phải** gồm 2 bước: ① chọn mẫu thích, ② lookbook (chỉ mở khi bấm **Xem lookbook**, sau đó tự cập nhật mỗi khi đổi thông tin).
- **Số đo**: chiều cao, cân nặng (**bắt buộc**), 3 vòng (không bắt buộc, có lời nhắc nhập thêm), hiện ngay dáng người suy ra. Chưa nhập chiều cao, cân nặng mà bấm xem lookbook thì trang báo "Cần nhập số đo để tư vấn phù hợp".
- **Sở thích** (không bắt buộc): dịp mặc (cưới hỏi, kỷ yếu, Tết, dạ tiệc, chụp ảnh), loại trang phục (áo dài, váy tiệc), màu yêu thích (đỏ, hồng, tím, trắng, cam, xanh). Sở thích dùng để lọc ứng viên, thứ tự vẫn do mô hình xếp; không còn mẫu nào khớp thì nới dần điều kiện (bỏ màu, rồi loại, rồi dịp) và báo cho khách.
- **Mẫu thích**: chọn ở cột phải (lưới mẫu lọc theo dịp, tối đa 5, không bắt buộc), xong bấm **Xem lookbook**.

Kết quả kiểu lookbook: mẫu phù hợp nhất hiện ảnh lớn kèm **bộ phối hoàn chỉnh** (trang phục + 2 phụ kiện do mô hình chọn, tổng giá cả set); 8 mẫu khác xếp bên dưới, bấm vào mẫu nào thì mẫu đó lên vị trí chính kèm bộ phối riêng. Bấm ảnh để xem lớn. Cuối trang có phần so sánh với gợi ý phổ biến.

Kiểm tra dữ liệu nhập (báo lỗi ngay dưới ô và một dòng tóm tắt cạnh nút Xem lookbook; máy chủ kiểm tra lại lần nữa): tên chỉ gồm chữ cái và khoảng trắng; chiều cao 130–200 cm, cân nặng 30–150 kg, vòng 1 60–150 cm, vòng 2 45–130 cm, vòng 3 60–160 cm, chỉ nhận số. Sản phẩm CostumeHub và dữ liệu Rent the Runway đều là trang phục nữ nên không có ô giới tính.

Đánh giá fold-in: `python src/foldin.py --eval`

### 4.3 Báo cáo Word
```
python report/build_report.py        # -> report/BaoCao_HocMayNangCao_NCF.docx
```

---

## 5. Kết quả

**Rent the Runway**: xem `runs/rtr/summary.csv` và báo cáo. Dữ liệu rất thưa (99,97%), đuôi dài (10% mẫu phổ biến nhất chiếm 54% lượt thuê), nên baseline phổ biến mạnh và việc dò tham số riêng cho từng mô hình là bắt buộc.

**Gợi ý cho khách mới** (dữ liệu demo, 71 khách bị giấu khỏi lúc train, Recall@10 trên 80 mẫu):

| Khách chọn k mẫu | Phổ biến | NeuMF fold-in (không số đo) | NeuMF fold-in + số đo |
|---|---|---|---|
| 0 | 0,291 | 0,253 | **0,308** |
| 1 | 0,304 | 0,355 | **0,388** |
| 3 | 0,293 | 0,416 | **0,417** |
| 5 | 0,326 | 0,451 | **0,466** |

Khi khách chưa chọn mẫu nào, chỉ bản có số đo vượt được baseline: số đo giúp đúng lúc khách mới chưa có thông tin nào khác. Khách chọn càng nhiều mẫu thì fold-in càng hiểu gu.

> Dữ liệu khách mô phỏng có quy luật biết trước, dùng để kiểm chứng mô hình và chạy demo. Kết luận về chất lượng mô hình lấy từ Rent the Runway.

## 6. Vấn đề gặp phải

| Vấn đề | Nguyên nhân | Cách xử lý |
|---|---|---|
| MLP ra HR@10 = 0 | 100% ReLU tầng cuối chết, đầu ra hằng số | Khởi tạo Xavier, bias 0 |
| MLP kẹt, early stopping dừng ở epoch 1 | Embedding std 0,01 quá nhỏ, gradient ≈ 0 | Embedding MLP std 0,05 |
| GMF seed 3 ra HR@10 = 0, embedding ≈ 0 | Weight decay của Adam cộng λθ vào gradient của **mọi** dòng embedding mỗi bước; Adam chuẩn hóa bước nên dòng không có trong batch bị kéo về 0 khoảng lr/bước | Embedding không dùng weight decay của Adam, thay bằng phạt L2 trên embedding của batch |
| GMF overfit sớm, thua baseline | Dữ liệu thưa, dùng chung siêu tham số | Early stopping, dò tham số riêng |
| Kết quả dao động | 1 seed | 3 seed |
| Đánh giá sampled có thể lệch | 99 mẫu âm ngẫu nhiên dễ xếp hạng | Thêm full-ranking |
| Khách mới không có embedding | NCF chỉ biết khách có trong dữ liệu train | Fold-in |
| Fold-in báo lỗi không có gradient | Bọc cả bước tối ưu trong `torch.no_grad()` | Chỉ tắt gradient khi chấm điểm |
| Mẫu chưa ai thuê không được gợi ý | Mô hình chỉ biết mẫu đã có tương tác | Đưa mọi mẫu vào, chấm điểm qua đặc trưng |

## 7. Tài liệu tham khảo
1. He et al. (2017). *Neural Collaborative Filtering*. WWW.
2. Rendle et al. (2020). *Neural Collaborative Filtering vs. Matrix Factorization Revisited*. RecSys.
3. Krichene & Rendle (2020). *On Sampled Metrics for Item Recommendation*. KDD.
4. Misra, Wan, McAuley (2018). *Decomposing Fit Semantics for Product Size Recommendation in Metric Spaces*. RecSys.
5. Glorot & Bengio (2010). *Understanding the difficulty of training deep feedforward neural networks*. AISTATS.
6. Kingma & Ba (2015). *Adam: A Method for Stochastic Optimization*. ICLR.
