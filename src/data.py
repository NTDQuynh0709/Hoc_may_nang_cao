"""Đọc dữ liệu và biến khách / trang phục thành vector số để đưa vào mạng MLP.

Ý tưởng: DÁNG NGƯỜI x KIỂU DÁNG TRANG PHỤC. Số đo quyết định kiểu dáng nào hợp (người nhỏ nhắn hợp váy ngắn/xòe,
dáng quả lê hợp xòe chữ A, ...). Dịp mặc và loại (áo dài / váy) là nhu cầu của khách -> chỉ dùng để LỌC, không đưa vào MLP.

Bài toán: với một cặp (khách, trang phục), dự đoán khách có thuê trang phục đó không (nhãn 1 / 0).

  Khách (17 số)      : chiều cao, cân nặng, vòng 1, vòng 2, vòng 3, BMI  -> chuẩn hóa z-score  (6)
                       vóc dáng, thể trạng, dáng 3 vòng (suy ra từ số đo) -> one-hot           (3 + 3 + 5)
  Trang phục (10 số) : phom (ôm / xòe chữ A / suông / đuôi cá)            -> one-hot           (4)
                       độ dài (ngắn/midi / dài)                            -> one-hot           (2)
                       vai (hở vai / có tay)                               -> one-hot           (2)
                       chất liệu (dày/cứng / mềm/rủ)                       -> one-hot           (2)

Dữ liệu (thư mục data/):
  costumehub_items.csv      66 trang phục: item, type, style, occasion, name, image, size_chart, status,
                            phom, do_dai, vai, chat_lieu
  costumehub_sim.csv        lượt thuê mô phỏng: user, item  (tạo bằng src/simulate.py)
  costumehub_sim_users.csv  số đo khách mô phỏng: user, height_cm, weight_kg, bust, waist, hip
"""
import os
import re

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

# ------------------------------------------------------------------ số đo -> dáng người

VOC_DANG = ["nhỏ nhắn", "trung bình", "cao"]
THE_TRANG = ["mảnh mai", "cân đối", "đầy đặn"]
DANG_3_VONG = ["quả lê", "tam giác ngược", "đồng hồ cát", "quả táo", "chữ nhật"]


def _so(v):
    """Chuyển về số thực > 0, ngược lại NaN (ô để trống / sai)."""
    try:
        v = float(v)
        return v if v > 0 else np.nan
    except (TypeError, ValueError):
        return np.nan


def body_profile(height_cm, weight_kg, bust=None, waist=None, hip=None):
    """Suy ra dáng người từ số đo. Thiếu số nào thì nhãn tương ứng để None.

    - Vóc dáng theo chiều cao (nữ Việt Nam): nhỏ nhắn < 155 cm <= trung bình < 165 cm <= cao.
    - Thể trạng theo BMI = cân nặng / chiều cao² (chuẩn châu Á): mảnh mai < 18,5 <= cân đối < 23 <= đầy đặn.
    - Dáng 3 vòng: hông hơn ngực > 5 cm -> quả lê; ngực hơn hông > 5 cm -> tam giác ngược;
      eo <= 75% trung bình ngực-hông -> đồng hồ cát; eo >= 85% -> quả táo; còn lại -> chữ nhật.
    """
    h, w, b, wa, hp = (_so(x) for x in (height_cm, weight_kg, bust, waist, hip))
    bmi = w / (h / 100) ** 2 if h == h and w == w else np.nan          # x == x là False khi x là NaN
    voc = None if h != h else "nhỏ nhắn" if h < 155 else "trung bình" if h < 165 else "cao"
    the_trang = None if bmi != bmi else "mảnh mai" if bmi < 18.5 else "cân đối" if bmi < 23 else "đầy đặn"
    dang = None
    if b == b and wa == wa and hp == hp:
        ratio = wa / ((b + hp) / 2)
        dang = ("quả lê" if hp - b > 5 else "tam giác ngược" if b - hp > 5 else
                "đồng hồ cát" if ratio <= 0.75 else "quả táo" if ratio >= 0.85 else "chữ nhật")
    return {"height_cm": h, "weight_kg": w, "bust": b, "waist": wa, "hip": hp, "bmi": bmi,
            "voc_dang": voc, "the_trang": the_trang, "dang_3_vong": dang}


# ------------------------------------------------------------------ vector đặc trưng

USER_NUM = ["height_cm", "weight_kg", "bust", "waist", "hip", "bmi"]
USER_CAT = {"voc_dang": VOC_DANG, "the_trang": THE_TRANG, "dang_3_vong": DANG_3_VONG}

# kiểu dáng trang phục: (cột trong costumehub_items.csv, tên hiển thị, các giá trị) -> mỗi thuộc tính one-hot
ITEM_ATTRS = [("phom", "Phom", ["ôm", "xòe chữ A", "suông", "đuôi cá"]),
              ("do_dai", "Độ dài", ["ngắn/midi", "dài"]),
              ("vai", "Vai", ["hở vai", "có tay"]),
              ("chat_lieu", "Chất liệu", ["dày/cứng", "mềm/rủ"])]
OCCASIONS = {                       # dịp mặc: chỉ dùng để LỌC trên web, không đưa vào MLP
    "Đám cưới, ăn hỏi": r"cưới|ăn hỏi", "Kỷ yếu, tốt nghiệp": r"kỷ yếu|tốt nghiệp", "Tết, lễ hội": r"tết|lễ hội",
    "Dạ tiệc, sự kiện": r"dạ tiệc|sự kiện|tiệc", "Chụp ảnh, du lịch": r"chụp ảnh|du lịch",
}


def occasion_tags(text):
    """Các nhóm dịp mà một trang phục phù hợp, ví dụ 'Dạ tiệc, sự kiện · Chụp ảnh' -> 2 nhóm."""
    return [k for k, pat in OCCASIONS.items() if re.search(pat, str(text), re.I)]


def fit_scaler(users):
    """Tính trung bình và độ lệch chuẩn của các số đo trên tập TRAIN (để chuẩn hóa z-score)."""
    return {c: (float(users[c].mean()), float(users[c].std() or 1.0)) for c in USER_NUM}


def user_vector(profile, scaler):
    """Vector 17 số của một khách. Số đo thiếu -> 0 (tức bằng trung bình sau chuẩn hóa)."""
    nums = [0.0 if profile[c] != profile[c] else (profile[c] - scaler[c][0]) / scaler[c][1] for c in USER_NUM]
    onehot = [1.0 if profile[c] == v else 0.0 for c, values in USER_CAT.items() for v in values]
    return np.array(nums + onehot, dtype=np.float32)


def item_matrix(items):
    """Ma trận (số trang phục, 10): one-hot phom + độ dài + vai + chất liệu."""
    return np.array([[1.0 if r[col] == v else 0.0 for col, _, values in ITEM_ATTRS for v in values]
                     for _, r in items.iterrows()], dtype=np.float32)


N_USER_FEATURES = len(USER_NUM) + sum(len(v) for v in USER_CAT.values())   # 17
N_ITEM_FEATURES = sum(len(v) for _, _, v in ITEM_ATTRS)                     # 10


# ------------------------------------------------------------------ đọc file

def load_items(path=os.path.join(DATA, "costumehub_items.csv")):
    """Các trang phục còn cho thuê, đánh chỉ số 0, 1, 2, ... theo thứ tự trong file."""
    items = pd.read_csv(path)
    return items[items["status"].fillna("Còn trống") == "Còn trống"].reset_index(drop=True)


def load(path=os.path.join(DATA, "costumehub_sim.csv")):
    """Trả về (lượt thuê, bảng dáng người của khách, bảng trang phục).

    - lượt thuê: DataFrame cột user, item (mỗi cặp chỉ tính 1 lần)
    - khách: DataFrame index = user, các cột của body_profile
    - trang phục: DataFrame các trang phục còn cho thuê, theo thứ tự cột 'item'
    """
    rents = pd.read_csv(path)[["user", "item"]].drop_duplicates()
    rents["user"] = rents["user"].astype(str)
    raw = pd.read_csv(os.path.splitext(path)[0] + "_users.csv")
    users = pd.DataFrame([body_profile(r["height_cm"], r["weight_kg"], r.get("bust"), r.get("waist"), r.get("hip"))
                          for r in raw.to_dict("records")], index=raw["user"].astype(str))
    items = load_items(os.path.join(os.path.dirname(os.path.abspath(path)), "costumehub_items.csv"))
    rents = rents[rents["user"].isin(users.index) & rents["item"].isin(items["item"])]
    return rents, users, items
