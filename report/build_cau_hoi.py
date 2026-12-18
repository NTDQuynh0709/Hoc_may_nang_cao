"""Sinh file Word các câu hỏi thường gặp khi bảo vệ đề tài, kèm câu trả lời.

  python report/build_cau_hoi.py        # ghi report/CauHoi_BaoVe.docx

Số liệu đọc từ dữ liệu và kết quả chạy thật (giống report/build_report.py).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_report as R  # noqa: E402
from build_report import Document, bullets, center, para, setup, table, th, vn  # noqa: E402


def qa(doc, n, question, answer, items=None, style="List Bullet"):
    para(doc, f"**Câu {n}: {question}**", indent=False, space_after=2)
    for a in ([answer] if isinstance(answer, str) else answer or []):
        para(doc, a)
    if items:
        bullets(doc, items, style=style)


def build(N, out):
    D, ck, summ, items, users, rents = N["D"], N["ck"], N["summ"], N["items"], N["users"], N["rents"]
    cfg, hid = ck["config"], ck["hidden"][0]
    g = {r["model"]: r for _, r in summ.iterrows()}
    pop, lin = g["Gợi ý phổ biến"], g["Không tầng ẩn (hồi quy logistic)"]
    one, three = g["MLP 1 tầng ẩn (16)"], g["MLP 3 tầng ẩn (32-16-8)"]
    nb = summ[summ["model"].str.endswith("bỏ số đo")].iloc[0]
    up = (one["recall"] / pop["recall"] - 1) * 100
    p1 = ck["n_in"] * hid + hid
    nr = R.th(len(rents))

    doc = Document()
    setup(doc)
    center(doc, "CÂU HỎI THƯỜNG GẶP KHI BẢO VỆ ĐỀ TÀI", 16, bold=True, after=4)
    center(doc, R.TITLE, 13, italic=True, after=14)

    # ------------------------------------------------------------------ A
    doc.add_heading("A. Tổng quan đề tài", 1)
    qa(doc, 1, "Trình bày ngắn gọn đề tài của nhóm.", [
        "Đề tài xây dựng hệ thống gợi ý trang phục cho thuê (áo dài, váy tiệc) theo dáng người của khách. Khách nhập "
        "chiều cao, cân nặng và ba vòng; hệ thống suy ra dáng người (vóc dáng, thể trạng, dáng ba vòng) rồi dùng mạng "
        "nơ-ron perceptron nhiều lớp (MLP) chấm điểm mức hợp giữa dáng người đó và kiểu dáng của từng trang phục (phom, "
        "độ dài, phần vai, chất liệu). Các mẫu được lọc theo dịp mặc, loại khách chọn, xếp theo điểm giảm dần, kèm size "
        "gợi ý.",
        f"Mạng MLP có một tầng ẩn {hid} nơ-ron, học từ lịch sử thuê của {len(users)} khách ({nr} lượt thuê, dữ "
        f"liệu mô phỏng) trên {len(items)} trang phục thật của website CostumeHub. Trên khách test chưa từng thấy, MLP "
        f"đạt Recall@10 = {vn(one['recall'])}, cao hơn mô hình tuyến tính ({vn(lin['recall'])}) và gợi ý theo độ phổ "
        f"biến ({vn(pop['recall'])}).",
    ])
    qa(doc, 2, "Bài toán thuộc loại học máy nào?",
       "Học có giám sát, cụ thể là phân loại nhị phân. Mỗi mẫu là một cặp (khách, trang phục), nhãn bằng 1 nếu khách đã "
       "thuê trang phục đó và 0 nếu chưa thuê. Sau khi học, đầu ra của mô hình được dùng để xếp hạng trang phục cho từng "
       "khách, nên về ứng dụng đây là một hệ gợi ý.")
    qa(doc, 3, "Đầu vào của mạng MLP là gì?",
       f"Một vector {ck['n_in']} số, ghép từ hai phần:",
       [f"**{D.N_USER_FEATURES} số mô tả khách**: 6 số đo đã chuẩn hóa z-score (chiều cao, cân nặng, vòng 1, vòng 2, "
        "vòng 3, BMI); one-hot vóc dáng (3: nhỏ nhắn, trung bình, cao); one-hot thể trạng (3: mảnh mai, cân đối, đầy "
        "đặn); one-hot dáng ba vòng (5: quả lê, tam giác ngược, đồng hồ cát, quả táo, chữ nhật).",
        f"**{D.N_ITEM_FEATURES} số mô tả trang phục**: one-hot phom (4: ôm, xòe chữ A, suông, đuôi cá), độ dài (2: "
        "ngắn/midi, dài), vai (2: hở vai, có tay), chất liệu (2: dày/cứng, mềm/rủ)."])
    qa(doc, 4, "Đầu ra của mạng là gì? Có phải xác suất khách thuê không?",
       "Đầu ra là một số trong khoảng (0, 1) qua hàm sigmoid, gọi là điểm phù hợp. Đây không phải xác suất thuê thực tế, "
       "vì khi huấn luyện, tỉ lệ mẫu nhãn 1 và nhãn 0 (1 : 4) do nhóm tự đặt qua lấy mẫu âm. Điểm này chỉ dùng để so sánh, "
       "xếp hạng các trang phục với nhau cho cùng một khách. Đầu ra của cả hệ thống là danh sách 9 trang phục điểm cao "
       "nhất sau khi lọc, mỗi mẫu kèm size gợi ý.")
    qa(doc, 5, "Ví dụ cụ thể với một khách?",
       "Khách cao 152 cm, nặng 50 kg, ba vòng 82–64–95. Hệ thống suy ra: nhỏ nhắn (dưới 155 cm), cân đối (BMI 21,6), "
       "dáng quả lê (hông lớn hơn ngực 13 cm) và mã hóa thành 17 số. Ghép 17 số này với 10 số kiểu dáng của từng mẫu, "
       "đưa qua mạng. Khi chọn dịp dạ tiệc, 9 mẫu đầu đều là váy xòe chữ A, phần lớn dài ngắn/midi, đứng đầu là váy trễ "
       "vai, đúng lời khuyên phối đồ cho người nhỏ nhắn dáng quả lê.")
    qa(doc, 6, "Vì sao không đưa dịp mặc, loại trang phục, giá thuê vào mạng?",
       "Vì chúng không liên quan tới dáng người. Không có lý do để người có số đo này phải đi dịp Tết hay mặc áo dài; đó "
       "là nhu cầu và ngân sách của khách. Nếu đưa vào, mạng sẽ học những tương quan vô nghĩa giữa số đo và dịp mặc. Vì "
       "vậy dịp mặc và loại chỉ dùng để lọc, còn mạng chỉ học quan hệ dáng người × kiểu dáng.")

    # ------------------------------------------------------------------ B
    doc.add_heading("B. Mô hình MLP", 1)
    qa(doc, 7, "Kiến trúc mạng thế nào? Số tham số tính ra sao?",
       f"Mạng gồm tầng đầu vào {ck['n_in']} số, một tầng ẩn {hid} nơ-ron dùng ReLU và một nơ-ron đầu ra dùng sigmoid: "
       "h = ReLU(W₁x + b₁), ŷ = σ(w₂ᵀh + b₂). Số tham số:",
       [f"Tầng ẩn: {ck['n_in']} × {hid} trọng số + {hid} độ lệch = {p1}.",
        f"Đầu ra: {hid} trọng số + 1 độ lệch = {hid + 1}.",
        f"Tổng: {ck['n_params']} tham số."])
    qa(doc, 8, "Vì sao phải dùng MLP, hồi quy logistic không được sao?",
       ["Vì mức hợp phụ thuộc vào sự kết hợp giữa dáng người và kiểu dáng: phom xòe chữ A hợp người dáng quả lê nhưng "
        "không phải lựa chọn tốt nhất cho người dáng đồng hồ cát; váy dài hợp người cao nhưng không hợp người nhỏ nhắn. "
        "Đây là quan hệ dạng XOR, mô hình tuyến tính không biểu diễn được.",
        "Cụ thể, điểm của hồi quy logistic là tổng “phần khách” và “phần trang phục”. Phần khách như nhau với mọi mẫu nên "
        "không làm thay đổi thứ tự: mọi khách nhận cùng một danh sách. Thực nghiệm xác nhận điều này: hồi quy logistic chỉ "
        f"đạt Recall@10 = {vn(lin['recall'])}, còn thấp hơn gợi ý phổ biến ({vn(pop['recall'])}); MLP đạt "
        f"{vn(one['recall'])}."])
    qa(doc, 9, "Chỉ có 1 tầng ẩn thì có còn là MLP không? Vì sao không dùng nhiều tầng?",
       ["Có. MLP là mạng có ít nhất một tầng ẩn với hàm kích hoạt phi tuyến. Theo định lý xấp xỉ vạn năng (Cybenko, "
        "1989; Hornik, 1991), một tầng ẩn đủ nơ-ron có thể xấp xỉ mọi hàm liên tục.",
        f"Nhóm đã thử cả 3 tầng ẩn (32-16-8). Validation loss của 1 tầng là {vn(one['val_loss'], 4)}, của 3 tầng là "
        f"{vn(three['val_loss'], 4)}, chênh nhau nhỏ hơn độ lệch chuẩn giữa các lần chạy (± {vn(three['val_loss_std'], 4)}). "
        f"Theo quy tắc một độ lệch chuẩn, nhóm chọn mạng đơn giản hơn: {ck['n_params']} tham số thay vì "
        f"{th(three['params'])}, ít nguy cơ overfitting hơn với dữ liệu nhỏ. Việc chọn chỉ dựa "
        "trên tập validation, không nhìn tập test."])
    qa(doc, 10, f"Vì sao tầng ẩn có {hid} nơ-ron?",
       f"Đầu vào chỉ có {ck['n_in']} số và dữ liệu nhỏ ({cfg['n_train']} khách train), nên nhóm chọn tầng ẩn nhỏ, cùng cỡ "
       "với số đầu vào, để đủ học các tương tác mà không quá nhiều tham số. Thực nghiệm với mạng lớn hơn (3 tầng, "
       "32-16-8) không cho kết quả tốt hơn rõ rệt, cho thấy dung lượng hiện tại là đủ.")
    qa(doc, 11, "Vì sao dùng ReLU ở tầng ẩn và sigmoid ở đầu ra?",
       "ReLU(z) = max(0, z) tạo tính phi tuyến, tính toán đơn giản và hạn chế gradient tiêu biến. Nếu không có hàm kích "
       "hoạt phi tuyến, nhiều tầng tuyến tính ghép lại vẫn là tuyến tính. Sigmoid ở đầu ra đưa giá trị về (0, 1), phù hợp "
       "với bài toán phân loại nhị phân và hàm mất mát cross-entropy.")
    qa(doc, 12, "Hàm mất mát là gì? Vì sao chọn hàm này?",
       "Binary cross-entropy: L = −[y·log ŷ + (1 − y)·log(1 − ŷ)], lấy trung bình trên mini-batch. Đây là hàm mất mát "
       "chuẩn cho phân loại nhị phân, tương ứng với cực đại hóa likelihood, phạt nặng dự đoán sai với độ tin cậy cao. "
       "Kết hợp với sigmoid, gradient tại đầu ra có dạng đơn giản ∂L/∂z = ŷ − y. Trong code dùng BCEWithLogitsLoss để "
       "tính sigmoid và cross-entropy cùng lúc, ổn định số học hơn.")
    qa(doc, 13, "Mạng được huấn luyện thế nào (lan truyền ngược, Adam)?",
       "Mỗi bước: (1) lan truyền thuận tính ŷ cho một mini-batch 256 mẫu; (2) tính loss; (3) lan truyền ngược dùng quy "
       "tắc đạo hàm hàm hợp tính gradient của mọi trọng số, từ tầng đầu ra về tầng ẩn (PyTorch làm tự động qua "
       "loss.backward()); (4) cập nhật trọng số bằng Adam với tốc độ học 0,005. Adam điều chỉnh bước cập nhật riêng cho "
       "từng tham số dựa trên trung bình động của gradient và bình phương gradient, nên hội tụ nhanh và ổn định hơn "
       "gradient descent thường. Trọng số khởi tạo Xavier, độ lệch bằng 0.")

    # ------------------------------------------------------------------ C
    doc.add_heading("C. Dữ liệu và huấn luyện", 1)
    qa(doc, 14, "Dữ liệu lấy ở đâu?",
       [f"Danh mục {len(items)} trang phục (ảnh, dịp mặc, bảng size) là dữ liệu thật của website CostumeHub; thuộc tính "
        "kiểu dáng do nhóm gán từ mô tả sản phẩm.",
        f"Khách hàng và lượt thuê là **dữ liệu mô phỏng** ({len(users)} khách, {nr} lượt thuê)" +
        ", vì website chưa có lịch sử thuê kèm số đo. Số đo sinh theo phân phối chuẩn; năm dáng ba vòng chia đều; 15% "
        "khách bỏ trống ba vòng. Mỗi lần thuê, khách chọn ngẫu nhiên một dịp, rồi chọn mẫu theo xác suất softmax của "
        "điểm = 1,5 × độ hợp dáng người – kiểu dáng (theo lời khuyên phối đồ) + độ hấp dẫn ngẫu nhiên của mẫu."])
    qa(doc, 15, "Dữ liệu mô phỏng theo luật, vậy mạng chỉ học lại luật nhóm đặt ra?",
       "Đúng là dữ liệu có quy luật do nhóm đặt, và đây là hạn chế lớn nhất của đề tài. Tuy nhiên mạng không được biết "
       "các luật đó: nó chỉ thấy số đo và các lượt thuê có nhiễu (khách không luôn chọn mẫu hợp nhất), và phải tự rút ra "
       "quan hệ. Kết quả chứng minh MLP có khả năng học quan hệ dáng người × kiểu dáng từ lịch sử thuê. Để khẳng định "
       "trên thực tế, cần thu thập dữ liệu thuê kèm số đo của khách thật.")
    qa(doc, 16, "Lấy mẫu âm (negative sampling) là gì? Vì sao cần?",
       "Lịch sử thuê chỉ cho biết khách đã thuê gì (nhãn 1), không có nhãn 0 rõ ràng. Với mỗi lượt thuê, nhóm chọn ngẫu "
       "nhiên 4 trang phục khách chưa thuê làm mẫu nhãn 0, và chọn lại ở mỗi epoch để mạng thấy nhiều mẫu âm khác nhau. "
       "Mẫu chưa thuê không chắc là không hợp, nhưng tính trung bình, mẫu đã thuê hợp hơn mẫu chọn ngẫu nhiên.")
    qa(doc, 17, "Chia dữ liệu train / validation / test thế nào? Vì sao chia theo khách?",
       f"Chia ngẫu nhiên theo khách: {cfg['n_train']} khách train (70%), {cfg['n_val']} validation (10%), {cfg['n_test']} "
       "test (20%). Toàn bộ lượt thuê của một khách thuộc cùng một tập, nên khách test hoàn toàn mới với mô hình, giống "
       "khách mới vào website. Train dùng để cập nhật trọng số; validation để chọn epoch dừng và số tầng ẩn; test chỉ dùng "
       "một lần để báo cáo kết quả cuối.")
    qa(doc, 18, "Xử lý overfitting thế nào?",
       f"Hai kỹ thuật: điều chuẩn L2 (weight decay 0,00001) và dừng sớm. Sau mỗi epoch tính loss trên tập validation; giữ "
       f"lại trọng số có validation loss nhỏ nhất, dừng khi {cfg['patience']} epoch liên tiếp không cải thiện. Với mô hình "
       f"trên web, validation loss nhỏ nhất ở epoch {cfg['best_epoch']}, dừng ở epoch {cfg['epochs_run']}, trọng số của "
       f"epoch {cfg['best_epoch']} được giữ lại.")
    qa(doc, 19, "Chuẩn hóa dữ liệu thế nào? Khách không nhập ba vòng thì sao?",
       "Các số đo được chuẩn hóa z-score: z = (x − trung bình) / độ lệch chuẩn, với trung bình và độ lệch chuẩn tính trên "
       "khách train để tránh rò rỉ thông tin từ tập test. Nếu khách không nhập ba vòng, z của ba vòng bằng 0 (tức bằng "
       "trung bình) và one-hot dáng ba vòng để toàn 0; mạng vẫn gợi ý dựa trên chiều cao, cân nặng, BMI.")
    qa(doc, 20, "Đã có số đo rồi sao còn đưa thêm nhãn dáng người? Có bị trùng không?",
       "Nhãn dáng người (nhỏ nhắn, quả lê…) được suy ra từ số đo theo ngưỡng chuyên môn, nên về thông tin có trùng một "
       "phần. Về lý thuyết MLP có thể tự học các ngưỡng này, nhưng với dữ liệu nhỏ, đưa sẵn tri thức chuyên môn dưới dạng "
       "đặc trưng (trích chọn đặc trưng) giúp mạng học dễ và nhanh hơn. Số đo gốc vẫn giữ để mạng phân biệt mức độ trong "
       "cùng một nhóm.")

    # ------------------------------------------------------------------ D
    doc.add_heading("D. Đánh giá và kết quả", 1)
    qa(doc, 21, "Recall@10 và NDCG@10 là gì?",
       "Với mỗi khách test, mô hình chấm điểm mọi trang phục, lấy 10 mẫu đầu. Recall@10 = số mẫu khách thật sự đã thuê "
       "nằm trong 10 mẫu đó / min(10, số mẫu khách đã thuê). NDCG@10 xét thêm vị trí: mẫu đúng đứng càng cao càng được "
       "nhiều điểm (chia cho log₂(vị trí + 1)), rồi chia cho giá trị lý tưởng để nằm trong [0, 1]. Kết quả lấy trung bình "
       "trên mọi khách test.")
    rows = [[r["model"] + (" (chọn)" if r["chosen"] else ""), R.pmv(r["recall"], r["recall_std"]),
             R.pmv(r["ndcg"], r["ndcg_std"])] for _, r in summ.iterrows()]
    qa(doc, 22, "Kết quả thực nghiệm thế nào?",
       f"Mỗi mô hình chạy 5 lần với 5 cách chia khách, kết quả trên {cfg['n_test']} khách test:")
    table(doc, ["Mô hình", "Recall@10", "NDCG@10"], rows, widths=[8, 4, 4])
    qa(doc, 23, f"MLP chỉ hơn gợi ý phổ biến khoảng {up:.0f}%, có đáng không?",
       ["Mức chênh không lớn, nhóm ghi nhận đây là hạn chế. Nguyên nhân: mạng chỉ nhìn kiểu dáng nên các mẫu cùng kiểu "
        "dáng có cùng điểm, không phân biệt được mẫu nào đẹp, được ưa chuộng hơn; còn gợi ý phổ biến tận dụng được độ hấp "
        "dẫn riêng của từng mẫu.",
        "Điểm quan trọng là MLP cá nhân hóa được: danh sách thay đổi theo số đo (khách nhỏ nhắn nhận váy ngắn xòe, khách "
        "cao nhận váy dài), trong khi gợi ý phổ biến đưa cùng một danh sách cho mọi người. Có thể cải thiện bằng cách thêm "
        "đặc trưng phân biệt từng mẫu, ví dụ đặc trưng trích từ ảnh."])
    qa(doc, 24, "Làm sao biết mô hình thật sự dùng số đo?",
       f"Nhóm làm thí nghiệm bỏ số đo: giữ nguyên mạng nhưng thay vector khách bằng toàn 0. Recall@10 giảm từ "
       f"{vn(one['recall'])} xuống {vn(nb['recall'])}, thấp hơn cả gợi ý phổ biến. Như vậy phần lớn khả năng gợi ý đến từ "
       "số đo cơ thể.")
    qa(doc, 25, "Vì sao nhiều mẫu có điểm bằng nhau? Xếp thứ tự thế nào?",
       "Vì mạng chỉ nhận 10 số kiểu dáng; các mẫu có cùng phom, độ dài, vai, chất liệu (ví dụ nhiều áo dài truyền thống) "
       "có cùng đầu vào nên cùng điểm. Khi bằng điểm, hệ thống xếp mẫu được thuê nhiều hơn trong tập train lên trước, để "
       "kết quả ổn định, không phụ thuộc thứ tự trong file.")

    # ------------------------------------------------------------------ E
    doc.add_heading("E. Hệ thống và hướng phát triển", 1)
    qa(doc, 26, "Size gợi ý có phải học máy không?",
       "Không. Size gợi ý là quy tắc: mỗi mẫu có bảng size S, M, L với khoảng chiều cao và ba vòng; hệ thống cộng số cm "
       "mà số đo của khách nằm ngoài khoảng của từng size và chọn size lệch ít nhất. Nếu lệch quá 10 cm, web khuyên khách "
       "hỏi cửa hàng để chỉnh hoặc may đo. Phần học máy của đề tài là mạng MLP xếp hạng trang phục.")
    qa(doc, 27, "Khách mới chưa thuê lần nào thì có gợi ý được không?",
       "Có. Mạng không học vector riêng cho từng khách theo mã ID mà chỉ dùng số đo, nên khách mới chỉ cần nhập số đo là "
       "có gợi ý ngay. Tương tự, trang phục mới chỉ cần gán bốn thuộc tính kiểu dáng là mạng chấm điểm được. Đây là ưu "
       "điểm so với lọc cộng tác, vốn cần lịch sử thuê.")
    qa(doc, 28, "Khi khách bấm “Xem gợi ý”, hệ thống làm những gì?", None, [
        "Kiểm tra số đo hợp lệ; suy ra vóc dáng, thể trạng, dáng ba vòng.",
        "Mã hóa thành 17 số (z-score với thông số đã lưu khi train, cộng one-hot).",
        f"Ghép với 10 số kiểu dáng của từng trang phục trong {len(items)} mẫu, đưa qua mạng để được điểm phù hợp.",
        "Lọc theo dịp mặc và loại khách chọn; sắp xếp theo điểm giảm dần, bằng điểm thì mẫu phổ biến hơn đứng trước.",
        "Lấy 9 mẫu đầu, tính size gợi ý cho từng mẫu, hiển thị kèm phần so sánh với gợi ý phổ biến.",
    ], style="List Number")
    qa(doc, 29, "Nhóm dùng những công cụ, thư viện nào?",
       "Python 3; PyTorch để xây dựng và huấn luyện mạng (tự động tính gradient, Adam); NumPy, pandas để xử lý dữ liệu và "
       "tính độ đo; Flask để làm web demo; Matplotlib để vẽ đường loss và biểu đồ so sánh.")
    qa(doc, 30, "Hạn chế và hướng phát triển?", None, [
        "Dữ liệu khách và lượt thuê là mô phỏng → thu thập dữ liệu thuê kèm số đo của khách thật để huấn luyện và đánh "
        "giá lại.",
        "Thuộc tính kiểu dáng gán tay, còn thô; nhiều mẫu cùng điểm → trích đặc trưng tự động từ ảnh sản phẩm bằng mạng "
        "nơ-ron tích chập (CNN).",
        "Size gợi ý là quy tắc → học size phù hợp từ phản hồi vừa / chật / rộng của khách.",
    ])
    doc.save(out)
    print("Đã ghi", out)


if __name__ == "__main__":
    build(R.load_numbers(), os.path.join(R.ROOT, "report", "CauHoi_BaoVe.docx"))
