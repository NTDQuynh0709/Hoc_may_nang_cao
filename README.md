# Gợi ý trang phục cá nhân hóa bằng Neural Collaborative Filtering

Đề tài môn **Học máy nâng cao**: *Nghiên cứu và ứng dụng mô hình Neural Collaborative Filtering (NCF) trong hệ thống gợi ý thuê trang phục cá nhân hóa, kết hợp thông tin số đo người dùng.*

Dự án gồm 2 phần:

1. **Thực nghiệm** trên bộ dữ liệu công khai Rent the Runway (192.544 lượt thuê thật): cài đặt GMF, MLP, NeuMF và bản mở rộng có đặc trưng số đo, so sánh với baseline, đánh giá theo đúng quy trình của bài báo gốc.
2. **Ứng dụng** vào web thuê trang phục CostumeHub: train trên lịch sử thuê của khách, xuất file gợi ý, trang chủ hiện mục **"Gợi ý cho bạn"**.

```
 Rent the Runway ─► run_experiments.py ─► runs/rtr/summary.csv ─► plots.py ─► runs/rtr/figures/*.png
 CSDL CostumeHub ─► export_costumehub.py ─► train.py --full ─► recommend.py ─► CostumeHub/ml/recommendations.json ─► web
```

---

## 1. Thuật toán và kỹ thuật học máy sử dụng

### 1.1 Mô hình

| # | Thuật toán | Vai trò trong dự án | File |
|---|---|---|---|
| 1 | **Collaborative Filtering với phản hồi ngầm** (implicit feedback) | Bài toán gốc: dự đoán khách có thuê một mẫu hay không, chỉ từ lịch sử thuê / yêu thích / đánh giá (không cần điểm số) | `data.py` |
| 2 | **Embedding** (học biểu diễn) | Mỗi khách và mỗi trang phục được biểu diễn bằng 1 vector học được. Tương đương lớp tuyến tính `z = Wᵀx` nhân với vector one-hot | `model.py` |
| 3 | **GMF** (Generalized Matrix Factorization) | Tích từng phần tử của 2 embedding rồi qua 1 nơ-ron. Đây là dạng tổng quát của Matrix Factorization, chỉ biểu diễn được quan hệ **tuyến tính** | `model.py: GMF` |
| 4 | **MLP** (Multi-Layer Perceptron) | Nối 2 embedding rồi đi qua các tầng ẩn ReLU (64→32→16→8), học được quan hệ **phi tuyến** giữa khách và trang phục | `model.py: MLP` |
| 5 | **NeuMF** (Neural Matrix Factorization) | Ghép GMF và MLP song song, nối đầu ra rồi qua 1 nơ-ron sigmoid. Đây là mô hình chính của bài báo NCF | `model.py: NeuMF` |
| 6 | **Pre-training** NeuMF | Khởi tạo NeuMF từ GMF và MLP đã train, trộn tầng đầu ra theo hệ số α = 0.5 | `model.py: load_pretrained` |
| 7 | **NeuMF / MLP + đặc trưng phụ** (*mở rộng của đề tài*) | Nhánh MLP nhận thêm số đo của khách (dáng người, chiều cao, cân nặng, vòng ngực, cỡ cup, tuổi) và loại trang phục. Đặc trưng phân loại dùng embedding, đặc trưng số được chuẩn hóa z-score | `model.py: SideFeatures` |
| 8 | **Baseline độ phổ biến** (Popularity) | Gợi ý mẫu được thuê nhiều nhất, làm mốc so sánh | `train.py` |
| 9 | **Chấm điểm mẫu chưa ai thuê qua đặc trưng** (giảm cold-start) | Với CostumeHub, mọi mẫu trong kho đều được đưa vào mô hình; mẫu chưa có lượt thuê được chấm điểm nhờ loại / dịp mặc / giá | `data.py: prepare(all_items=True)` |

### 1.2 Huấn luyện

| # | Kỹ thuật | Chi tiết |
|---|---|---|
| 10 | **Binary Cross-Entropy** (log loss) | Hàm mất mát phân loại nhị phân; sigmoid gộp trong `BCEWithLogitsLoss` cho ổn định số |
| 11 | **Negative sampling** | Mỗi lượt thuê thật (nhãn 1) ghép với 4 mẫu khách chưa thuê (nhãn 0), lấy ngẫu nhiên lại mỗi epoch, vector hóa bằng numpy |
| 12 | **Lan truyền ngược + Adam** | Gradient tính bằng backpropagation (autograd PyTorch), tối ưu bằng Adam |
| 13 | **Mini-batch** | Batch 256 mẫu; mỗi batch: forward → loss → backward → cập nhật |
| 14 | **Khởi tạo Xavier/Glorot + bias 0** | Tránh ReLU "chết" (đầu ra hằng số). Embedding GMF std 0.01, embedding MLP std 0.05 (xem mục 6) |
| 15 | **Early stopping** | Dừng khi NDCG@10 trên validation không tăng sau 3 epoch, giữ trọng số tốt nhất |
| 16 | **Weight decay (L2)** và **Dropout** | Chống overfitting; weight decay được dò cùng learning rate |
| 17 | **Dò siêu tham số** (grid search) | lr ∈ {0.0005, 0.001, 0.005} × weight decay ∈ {0, 1e-5}, chọn **riêng cho từng mô hình** theo validation |

### 1.3 Đánh giá

| # | Kỹ thuật | Chi tiết |
|---|---|---|
| 18 | **Leave-one-out theo thời gian** | Lượt thuê cuối của mỗi khách dùng làm test, lượt kế cuối làm validation, phần còn lại để train. Không xáo ngẫu nhiên, để tránh dùng tương lai đoán quá khứ |
| 19 | **HR@10** (Hit Ratio) | Tỉ lệ khách có mẫu thật nằm trong top 10 |
| 20 | **NDCG@10** | Như HR nhưng thưởng nhiều hơn khi mẫu thật đứng cao |
| 21 | **Sampled evaluation** | Xếp hạng mẫu thật giữa 99 mẫu âm ngẫu nhiên (như bài báo gốc) |
| 22 | **Full-ranking evaluation** | Xếp hạng giữa **toàn bộ** 5.700 mẫu, vì kiểu sampled có thể làm lệch kết luận (Krichene & Rendle, 2020) |
| 23 | **Nhiều seed** | Mỗi mô hình chạy 3 seed, báo cáo trung bình ± độ lệch chuẩn |
| 24 | **Ablation study** | Thay đổi số tầng ẩn (0–3), kích thước embedding (8–64), số mẫu âm (1–8) |

### 1.4 Liên hệ nội dung môn học

| Bài | Nội dung môn | Xuất hiện trong dự án |
|---|---|---|
| Bài 1 | Học có giám sát, ERM, phân loại nhị phân | Gợi ý = phân loại nhị phân "thuê / không thuê", tối thiểu hóa rủi ro thực nghiệm trên BCE |
| Bài 1 | Học biểu diễn (representation learning) | Embedding khách và trang phục |
| Bài 2 | Nơ-ron `z = wᵀx + b`, perceptron | Embedding = lớp tuyến tính trên vector one-hot; tầng đầu ra NeuMF là 1 nơ-ron |
| Bài 3 | Perceptron không giải được XOR | GMF / MLP không có tầng ẩn chỉ tạo ranh giới tuyến tính; ablation `mlp_L0` minh họa giới hạn này |
| Bài 4 | MLP, ReLU, sigmoid, BCE, backprop | Nhánh MLP của NCF |
| Bài 4 | Mini-batch, train/val/test, early stopping, overfitting | Quy trình huấn luyện; đường cong train/val loss |
| Bài 4 | "Khi nào ReLU ngừng cập nhật?", tình huống gradient ≈ 0 | Lỗi thực tế đã gặp và sửa bằng khởi tạo Xavier + std embedding (mục 6) |
| Bài 4 | Dữ liệu mất cân bằng | Tỉ lệ dương:âm = 1:4 do negative sampling; ablation số mẫu âm |

---

## 2. Cấu trúc mã nguồn

```
src/data.py              đọc dữ liệu + đặc trưng số đo, chia leave-one-out, lấy mẫu âm
src/model.py             GMF, MLP, NeuMF, SideFeatures (PyTorch)
src/metrics.py           HR@K, NDCG@K, xếp hạng sampled và full
src/train.py             huấn luyện 1 mô hình (early stopping, đánh giá, --full cho web)
src/run_experiments.py   dò siêu tham số → mô hình chính × 3 seed → ablation
src/plots.py             biểu đồ so sánh, đường cong học, ablation
src/data_stats.py        thống kê dữ liệu (độ thưa, đuôi dài)
src/export_costumehub.py xuất tương tác + thông tin trang phục từ CSDL CostumeHub (chỉ đọc)
src/recommend.py         sinh top-10 gợi ý mỗi khách → CSV + JSON cho web
tests/smoke_test.py      kiểm tra toàn bộ quy trình trên dữ liệu giả
report/                  báo cáo môn học
data/, runs/             dữ liệu và kết quả (tự sinh, không commit)
```

---

## 3. Cài đặt

Yêu cầu: Python 3.10+ (đã thử với 3.12), Windows / macOS / Linux, không cần GPU.

```
python -m venv .venv
.venv\Scripts\activate                 (macOS/Linux: source .venv/bin/activate)
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
copy .env.example .env                 (macOS/Linux: cp .env.example .env)
```

Kiểm tra cài đặt (khoảng 2 phút, không cần tải dữ liệu):

```
python tests/smoke_test.py
```

Kết quả mong đợi là dòng `OK: mọi kiểm tra đều qua`. Bài kiểm tra dùng dữ liệu giả có quy luật và yêu cầu **mọi** mô hình phải thắng hẳn baseline phổ biến, nên bắt được lỗi kiểu ReLU chết.

---

## 4. Cách dùng

### 4.1 Thực nghiệm trên Rent the Runway

Tải `renttherunway_final_data.json.gz` (khoảng 30MB) từ https://cseweb.ucsd.edu/~jmcauley/datasets.html#clothing_fit vào thư mục `data/`.

```
python src/data_stats.py      --data rtr --path data/renttherunway_final_data.json.gz --out runs/rtr
python src/run_experiments.py --data rtr --path data/renttherunway_final_data.json.gz
python src/plots.py           --run runs/rtr
```

`run_experiments.py` chạy 3 bước (có thể chạy riêng bằng `--stages`):

| Bước | Nội dung | Kết quả |
|---|---|---|
| `tune` | Dò lr × weight decay cho từng mô hình trên validation | `tuning.csv`, `tuned.json` |
| `main` | Popularity, GMF, MLP, MLP+đặc trưng, NeuMF, NeuMF pre-train, NeuMF+đặc trưng × 3 seed | `results.csv`, `summary.csv` |
| `ablation` | Số tầng ẩn, kích thước embedding, số mẫu âm | thêm vào `results.csv` |

Thời gian chạy toàn bộ trên CPU laptop: khoảng 2–3 giờ. Chạy nhanh để thử: `--stages main --seeds 1 --epochs 5`.

Biểu đồ được lưu trong `runs/rtr/figures/`: `compare_models.png`, `learning_curves.png`, `ablation_*.png`, `data_stats.png`.

Train riêng một mô hình:

```
python src/train.py --data rtr --path data/renttherunway_final_data.json.gz --model neumf_f --save runs/neumf_f.pt
```

| Tham số | Mặc định | Ý nghĩa |
|---|---|---|
| `--model` | `neumf` | `pop`, `gmf`, `mlp`, `mlp_f`, `neumf`, `neumf_f` |
| `--dim` | 16 | kích thước embedding GMF |
| `--layers` | `64,32,16,8` | số đầu là tổng embedding MLP, các số sau là tầng ẩn |
| `--num-neg` | 4 | số mẫu âm cho mỗi mẫu dương |
| `--lr`, `--weight-decay` | 0.001, 0 | Adam |
| `--epochs`, `--patience` | 20, 3 | early stopping theo NDCG@10 validation |
| `--full` | tắt | train trên toàn bộ dữ liệu (cho web), không đánh giá |
| `--seed`, `--data-seed` | 42, 0 | seed train / seed chia dữ liệu |

### 4.2 Đưa gợi ý lên web CostumeHub

CSDL CostumeHub chạy trong Docker và **không mở cổng mạng**, nên script đọc qua `docker exec` + `psql COPY` (chỉ đọc, không cần mật khẩu). Cấu hình nằm trong `.env` (`DB_DOCKER_CONTAINER=costumehub_db`).

```
# 1. Bật Docker Desktop và web CostumeHub (docker compose up -d trong thư mục CostumeHub)
# 2. Xuất lịch sử thuê / yêu thích / đánh giá + thông tin trang phục
python src/export_costumehub.py

# 3. Train trên TOÀN BỘ dữ liệu (--full), nếu không 2 lượt thuê gần nhất của mỗi khách sẽ bị bỏ
python src/train.py --data costumehub --path data/costumehub_interactions.csv --model neumf_f --min-interactions 2 --full --epochs 10 --lr 0.005 --weight-decay 1e-5 --save runs/web.pt

# 4. Sinh gợi ý vào thư mục ml/ của CostumeHub
python src/recommend.py --ckpt runs/web.pt --json ../CostumeHub-demo-main/CostumeHub-demo-main/ml/recommendations.json
```

Trang chủ CostumeHub tự đọc file mới, không cần khởi động lại:

| Khách | Hiển thị |
|---|---|
| Đã đăng nhập, có lịch sử | **"Gợi ý cho bạn"**: 6 mẫu từ mô hình, bỏ mẫu đã thuê và mẫu ngừng cho thuê; thiếu thì bù bằng mẫu phổ biến |
| Đã đăng nhập, chưa có trong mô hình | **"Có thể bạn sẽ thích"**: mẫu phổ biến |
| Chưa đăng nhập, hoặc chưa có file gợi ý | Trang chủ như cũ |

Kiểm tra: đăng nhập `khachhang` / `123456` (tài khoản demo) tại http://127.0.0.1:3001, trang chủ có mục "Gợi ý cho bạn" phía trên "Mới về". Lần đầu sau khi cập nhật code cần `docker compose up -d --build web` để container web nhận code mới và thư mục `ml/`.

> **Dữ liệu demo cho lọc cộng tác.** Ban đầu CSDL chỉ có 1 khách có lịch sử thuê, không đủ để lọc cộng tác học được gì. Script `seed/seed-ncf-demo.js` (trong repo CostumeHub) thêm 64 mẫu thuộc 7 dòng trang phục và 120 khách demo thuộc 8 nhóm gu, với 815 đơn đã hoàn tất trong quá khứ (`DataKind = 'demo'`, ẩn khi `DEMO_DATA=false`, không chiếm lịch):
>
> ```
> docker cp seed/seed-ncf-demo.js costumehub_web:/app/seed/
> docker exec costumehub_web node seed/seed-ncf-demo.js          # tạo
> docker exec costumehub_web node seed/seed-ncf-demo.js --xoa    # gỡ sạch
> ```
>
> Đánh giá trên dữ liệu này (`run_experiments.py --data costumehub --stages tune,main --epochs 60 --patience 8`, 3 seed, full-ranking trên 144 mẫu): baseline phổ biến HR@10 = 0,157; GMF 0,523; NeuMF 0,526; **NeuMF + đặc trưng 0,551**. Lưu ý đây là dữ liệu mô phỏng có quy luật gu rõ ràng, nên điểm cao hơn nhiều so với dữ liệu thật Rent the Runway; kết luận chính vẫn lấy từ Rent the Runway.

### 4.3 Sinh báo cáo Word

```
python report/build_report.py
```

Ghi `report/BaoCao_HocMayNangCao_NCF.docx`. Mọi bảng số liệu (thống kê dữ liệu, dò tham số, so sánh mô hình, chi phí, ví dụ gợi ý, ablation) và biểu đồ được đọc từ `runs/rtr/`, nên chạy lại sau mỗi lần chạy thí nghiệm. Mở file trong Word, chọn **Yes** khi được hỏi cập nhật trường để hiện mục lục.

---

## 5. Kết quả

Xem `runs/rtr/summary.csv` sau khi chạy, và báo cáo trong `report/`. Một vài nhận xét quan trọng:

- Dữ liệu rất thưa (99,97%). Trung vị 1 lượt thuê mỗi khách; chỉ 15% khách có từ 3 lượt trở lên.
- Đuôi dài: 10% mẫu phổ biến nhất chiếm 54% lượt thuê, nên **baseline phổ biến rất mạnh**. Lượt chạy sơ bộ chưa dò tham số cho thấy GMF còn thua baseline này, vì vậy bước dò siêu tham số riêng cho từng mô hình là bắt buộc.

---

## 6. Vấn đề gặp phải và cách xử lý

| Vấn đề | Nguyên nhân | Cách xử lý |
|---|---|---|
| MLP cho HR@10 = 0 (tệ hơn ngẫu nhiên) | 100% ReLU tầng cuối "chết", đầu ra hằng số | Khởi tạo Xavier + bias 0 cho các lớp Linear |
| MLP kẹt ở loss ≈ 0.5, early stopping dừng ở epoch 1 | Embedding std 0.01 quá nhỏ, tín hiệu qua 3 tầng ẩn gần bằng 0 | Embedding MLP std 0.05 (GMF giữ 0.01 vì tốt nhất ở mức đó) |
| GMF overfit từ epoch 4 | Nhiều tham số (344 nghìn), dữ liệu thưa | Early stopping + dò weight decay |
| So sánh không công bằng | Dùng chung siêu tham số cho mọi mô hình | Dò riêng từng mô hình trên validation |
| Kết quả dao động | 1 seed | 3 seed, báo cáo trung bình ± độ lệch chuẩn |
| Mô hình cho web bỏ mất 2 lượt thuê mới nhất | Leave-one-out giữ lại để đánh giá | Chế độ `--full` |
| Không kết nối được CSDL CostumeHub | Postgres trong Docker không mở cổng | Đọc qua `docker exec` + `psql COPY` |
| Danh sách gợi ý trên web rỗng | Mô hình chỉ biết mẫu đã từng được thuê; khách demo đã thuê hết các mẫu đó | Đưa toàn bộ mẫu trong kho vào mô hình, mẫu chưa ai thuê chấm điểm qua đặc trưng |

## 7. Hạn chế và hướng phát triển

- **Cold-start**: mẫu chưa ai thuê đã được chấm điểm qua đặc trưng, nhưng mẫu thêm vào kho **sau** lần train thì phải train lại mới có; khách mới nhận mẫu phổ biến.
- Train lại thủ công. Có thể đặt lịch chạy định kỳ (hằng đêm).
- Chưa dùng phản hồi vừa size (`fit`: vừa / chật / rộng) làm trọng số mẫu dương, và chưa dùng ảnh trang phục.

## 8. Tài liệu tham khảo

1. He, X., Liao, L., Zhang, H., Nie, L., Hu, X., Chua, T.-S. (2017). *Neural Collaborative Filtering*. WWW.
2. Rendle, S., Krichene, W., Zhang, L., Anderson, J. (2020). *Neural Collaborative Filtering vs. Matrix Factorization Revisited*. RecSys.
3. Krichene, W., Rendle, S. (2020). *On Sampled Metrics for Item Recommendation*. KDD.
4. Misra, R., Wan, M., McAuley, J. (2018). *Decomposing Fit Semantics for Product Size Recommendation in Metric Spaces*. RecSys. (bộ dữ liệu Rent the Runway)
5. Glorot, X., Bengio, Y. (2010). *Understanding the difficulty of training deep feedforward neural networks*. AISTATS.
6. Kingma, D. P., Ba, J. (2015). *Adam: A Method for Stochastic Optimization*. ICLR.
