"""Đọc dữ liệu và biến khách / trang phục thành vector số để đưa vào mạng MLP.

Bài toán: với một cặp (khách, trang phục), dự đoán khách có thuê trang phục đó không (nhãn 1 / 0).
Mạng MLP chỉ nhận số, nên mỗi khách và mỗi trang phục được mã hóa thành một vector đặc trưng:

  Khách (17 số)      : chiều cao, cân nặng, vòng 1, vòng 2, vòng 3, BMI  -> chuẩn hóa z-score
                       vóc dáng, thể trạng, dáng 3 vòng (suy ra từ số đo) -> one-hot
  Trang phục (9 số)  : loại (áo dài / váy tiệc / phụ kiện)              -> one-hot
                       dịp mặc (5 nhóm, một mẫu có thể hợp nhiều dịp)    -> multi-hot
                       giá thuê                                        -> chuẩn hóa z-score

Dữ liệu (thư mục data/):
  costumehub_items.csv      danh sách sản phẩm (item, type, occasion, price, name, image, status)
  costumehub_sim.csv        lượt thuê: user, item, ts, kind  (sinh bởi src/simulate_customers.py)
  costumehub_sim_users.csv  số đo khách: user, height_cm, weight_kg, bust, waist, hip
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

ITEM_TYPES = ["Áo dài", "Váy tiệc", "Phụ kiện"]
OCCASIONS = {                       # tên nhóm dịp -> biểu thức tìm trong cột occasion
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


def item_matrix(items, price_mean=None, price_std=None):
    """Ma trận (số trang phục, 9): one-hot loại + multi-hot dịp + giá chuẩn hóa."""
    price = items["price"].astype(float)
    price_mean = price.mean() if price_mean is None else price_mean
    price_std = price.std() if price_std is None else price_std
    rows = []
    for _, r in items.iterrows():
        tags = occasion_tags(r["occasion"])
        rows.append([1.0 if r["type"] == t else 0.0 for t in ITEM_TYPES]
                    + [1.0 if k in tags else 0.0 for k in OCCASIONS]
                    + [(float(r["price"]) - price_mean) / price_std])
    return np.array(rows, dtype=np.float32), float(price_mean), float(price_std)


N_USER_FEATURES = len(USER_NUM) + sum(len(v) for v in USER_CAT.values())   # 17
N_ITEM_FEATURES = len(ITEM_TYPES) + len(OCCASIONS) + 1                       # 9


# ------------------------------------------------------------------ đọc file

def load_items(path=os.path.join(DATA, "costumehub_items.csv")):
    """Các sản phẩm còn cho thuê, đánh chỉ số 0, 1, 2, ... theo thứ tự trong file."""
    items = pd.read_csv(path)
    return items[items["status"].fillna("Còn trống") == "Còn trống"].reset_index(drop=True)


def load(path=os.path.join(DATA, "costumehub_sim.csv")):
    """Trả về (lượt thuê, bảng dáng người của khách, bảng trang phục).

    - lượt thuê: DataFrame cột user, item (mỗi cặp chỉ tính 1 lần)
    - khách: DataFrame index = user, các cột của body_profile
    - trang phục: DataFrame các sản phẩm còn cho thuê, theo thứ tự cột 'item'
    """
    rents = pd.read_csv(path)[["user", "item"]].drop_duplicates()
    rents["user"] = rents["user"].astype(str)

    raw = pd.read_csv(os.path.splitext(path)[0] + "_users.csv")
    users = pd.DataFrame([body_profile(r["height_cm"], r["weight_kg"], r.get("bust"), r.get("waist"), r.get("hip"))
                          for r in raw.to_dict("records")], index=raw["user"].astype(str))

    items = load_items(os.path.join(os.path.dirname(os.path.abspath(path)), "costumehub_items.csv"))

    rents = rents[rents["user"].isin(users.index) & rents["item"].isin(items["item"])]   # chỉ giữ khách có số đo
    return rents, users, items
