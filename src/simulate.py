"""Tạo dữ liệu mô phỏng: khách (số đo) và lượt thuê, theo nguyên tắc DÁNG NGƯỜI x KIỂU DÁNG TRANG PHỤC.

  python src/simulate.py      # ghi data/costumehub_sim_users.csv và data/costumehub_sim.csv (seed 0)

Cách tạo:
  1. 300 khách nữ. Chiều cao ~ N(158, 6,5) cm, BMI ~ N(20,5; 2,6). 5 dáng 3 vòng chia ĐỀU (60 khách mỗi dáng),
     3 vòng được sinh cho khớp với dáng đó. 15% khách không nhập 3 vòng (giống khách thật hay bỏ trống).
  2. Mỗi khách thuê 6-14 lần. Mỗi lần:
       - chọn DỊP MẶC ngẫu nhiên (dịp mặc là nhu cầu, không phụ thuộc dáng người);
       - trong các mẫu hợp dịp đó, mỗi mẫu có điểm = 1,5 x (độ hợp kiểu dáng với dáng người, theo bảng RULES)
         + độ hấp dẫn riêng của mẫu (ngẫu nhiên); chọn mẫu với xác suất tỉ lệ e^điểm (softmax).
     Vì là xác suất nên khách KHÔNG luôn chọn đúng quy tắc: dữ liệu có nhiễu như thật.
Mô hình MLP không được biết bảng RULES; nó phải tự học quan hệ số đo -> kiểu dáng từ lượt thuê.
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data as D  # noqa: E402

# dáng người -> kiểu dáng hợp (+1) / không hợp (-1). Dựa trên lời khuyên phối đồ phổ biến theo dáng người.
RULES = {
    "cao":            {"dài": +1, "đuôi cá": +1},
    "nhỏ nhắn":       {"ngắn/midi": +1, "xòe chữ A": +1, "dài": -1, "đuôi cá": -1},
    "mảnh mai":       {"xòe chữ A": +1, "dày/cứng": +1},
    "đầy đặn":        {"suông": +1, "mềm/rủ": +1, "ôm": -1, "đuôi cá": -1},
    "quả lê":         {"xòe chữ A": +1, "hở vai": +1, "ôm": -1, "đuôi cá": -1},
    "tam giác ngược": {"xòe chữ A": +1, "có tay": +1, "hở vai": -1},
    "đồng hồ cát":    {"ôm": +1, "đuôi cá": +1, "suông": -1},
    "quả táo":        {"suông": +1, "mềm/rủ": +1, "ôm": -1},
    "chữ nhật":       {"xòe chữ A": +1, "suông": -1},
}
STRENGTH = 1.5          # độ mạnh của quy luật dáng người (càng lớn khách càng chọn đúng quy tắc)


def body_fit(profile, item):
    """Tổng điểm hợp kiểu dáng của một mẫu với dáng người (cộng các quy tắc khớp)."""
    labels = [profile[k] for k in ("voc_dang", "the_trang", "dang_3_vong") if profile[k]]
    attrs = [item[col] for col, _, _ in D.ITEM_ATTRS]
    return sum(RULES.get(l, {}).get(a, 0) for l in labels for a in attrs)


def make_user(rng, shape):
    """Số đo một khách có dáng 3 vòng `shape` (khớp với cách phân loại trong data.body_profile)."""
    h = float(np.clip(rng.normal(158, 6.5), 145, 178))
    bmi = float(np.clip(rng.normal(20.5, 2.6), 16, 30))
    w = bmi * (h / 100) ** 2
    mid = 84 + (bmi - 20.5) * 2.2 + rng.normal(0, 1.5)
    bust, hip, ratio = {"quả lê": (mid - 4, mid + 5, 0.79), "tam giác ngược": (mid + 5, mid - 4, 0.79),
                        "đồng hồ cát": (mid, mid + 1, 0.70), "quả táo": (mid + 1, mid, 0.89),
                        "chữ nhật": (mid, mid + 1, 0.80)}[shape]
    waist = ratio * (bust + hip) / 2
    return round(h, 1), round(w, 1), round(bust), round(waist), round(hip)


def main(n_users=300, seed=0, out=D.DATA):
    rng = np.random.default_rng(seed)
    items = D.load_items(os.path.join(out, "costumehub_items.csv"))
    occ = {k: [i for i in range(len(items)) if k in D.occasion_tags(items.loc[i, "occasion"])] for k in D.OCCASIONS}
    appeal = rng.normal(0, 0.3, len(items))                     # độ hấp dẫn riêng của từng mẫu (màu, ảnh đẹp...)
    users, rents = [], []
    for u in range(n_users):
        uid = f"KH{u + 1:04d}"
        shape = D.DANG_3_VONG[u % len(D.DANG_3_VONG)]           # chia đều 5 dáng
        h, w, b, wa, hp = make_user(rng, shape)
        profile = D.body_profile(h, w, b, wa, hp)               # dáng người thật (dùng để mô phỏng lựa chọn)
        hide = rng.random() < 0.15                              # 15% khách không nhập 3 vòng
        users.append((uid, h, w) + ((None, None, None) if hide else (b, wa, hp)))
        fit = np.array([body_fit(profile, items.loc[i]) for i in range(len(items))])
        taken = set()
        for _ in range(int(rng.integers(6, 15))):
            cands = [i for i in occ[rng.choice(list(D.OCCASIONS))] if i not in taken]
            if not cands:
                continue
            score = STRENGTH * fit[cands] + appeal[cands]
            p = np.exp(score - score.max())
            i = int(rng.choice(cands, p=p / p.sum()))
            taken.add(i)
            rents.append((uid, int(items.loc[i, "item"])))
    pd.DataFrame(users, columns=["user", "height_cm", "weight_kg", "bust", "waist", "hip"]).to_csv(
        os.path.join(out, "costumehub_sim_users.csv"), index=False)
    pd.DataFrame(rents, columns=["user", "item"]).to_csv(os.path.join(out, "costumehub_sim.csv"), index=False)
    return users, rents


if __name__ == "__main__":
    users, rents = main()
    df = pd.read_csv(os.path.join(D.DATA, "costumehub_sim_users.csv"))
    prof = [D.body_profile(*r[1:]) for r in df.itertuples(index=False)]
    print(f"{len(users)} khách, {len(rents)} lượt thuê")
    for k in ("voc_dang", "the_trang", "dang_3_vong"):
        print(k, pd.Series([p[k] for p in prof]).value_counts(dropna=False).to_dict())
