"""Sinh khách mô phỏng có "gu" từ danh sách sản phẩm CostumeHub (không ghi gì vào CostumeHub).

Lọc cộng tác cần nhiều khách có lịch sử, trong khi website demo chỉ có 1 khách thật. Script tạo khách
mô phỏng theo nhóm gu (loại trang phục + dịp mặc), mỗi khách 4–10 lượt thuê (85% đúng gu, 15% ngẫu
nhiên), phụ kiện thuê kèm theo gu, chiều cao / cân nặng theo phân bố riêng của từng nhóm gu
(quy luật giả định), rồi gộp với lịch sử thật. Ghi thêm <out>_users.csv (số đo khách).

  python src/simulate_customers.py                       # data/costumehub_items.csv -> data/costumehub_sim.csv
  python src/train.py --data costumehub --path data/costumehub_sim.csv --model neumf_f ...

Đây là dữ liệu MÔ PHỎNG có quy luật biết trước: dùng để kiểm chứng mô hình học đúng quy luật và để
chạy web demo, KHÔNG dùng để kết luận về chất lượng mô hình trên khách thật (xem Rent the Runway).
"""
import argparse
import os
import re

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# nhóm gu = loại + biểu thức dịp mặc; acc = phụ kiện hay thuê kèm;
# (chiều cao TB, cân nặng TB, độ lệch eo) cm / kg / cm - QUY LUẬT GIẢ ĐỊNH để mô phỏng mối liên hệ
# dáng người - gu; độ lệch chuẩn 5 cm / 6 kg nên các nhóm chồng lấn nhiều (số đo chỉ là tín hiệu vừa phải).
# 3 vòng sinh theo cân nặng (+0,6 cm mỗi kg so với 50 kg) quanh mốc 84-66-90, cộng độ lệch eo của nhóm.
TASTES = [
    ("Áo dài cưới hỏi", "Áo dài", r"cưới|ăn hỏi", r"cưới|tiệc", (157, 52, 0)),
    ("Áo dài kỷ yếu", "Áo dài", r"kỷ yếu|tốt nghiệp", None, (156, 45, 0)),
    ("Áo dài Tết, lễ hội", "Áo dài", r"tết|lễ hội", None, (155, 53, 2)),
    ("Áo dài chụp ảnh, du lịch", "Áo dài", r"chụp ảnh|du lịch", r"chụp ảnh", (160, 48, -2)),
    ("Váy dạ tiệc, sự kiện", "Váy tiệc", r"dạ tiệc|sự kiện", r"tiệc|sự kiện", (166, 54, -5)),
    ("Váy chụp ảnh, du lịch", "Váy tiệc", r"chụp ảnh|du lịch", r"chụp ảnh", (162, 50, -2)),
    ("Váy dự cưới", "Váy tiệc", r"cưới", r"tiệc", (158, 60, 4)),
]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--items", default=os.path.join(ROOT, "data", "costumehub_items.csv"))
    p.add_argument("--real", default=os.path.join(ROOT, "data", "costumehub_interactions.csv"),
                   help="lịch sử thật để gộp vào (bỏ qua nếu không có)")
    p.add_argument("--out", default=os.path.join(ROOT, "data", "costumehub_sim.csv"))
    p.add_argument("--users", type=int, default=300)
    p.add_argument("--in-taste", type=float, default=0.85, help="tỉ lệ lượt thuê đúng gu")
    p.add_argument("--seed", type=int, default=0)
    a = p.parse_args()

    rng = np.random.default_rng(a.seed)
    items = pd.read_csv(a.items)
    items = items[items["status"].fillna("Còn trống") == "Còn trống"]
    occ = items["occasion"].fillna("").str.lower()
    mains = items[items["type"] != "Phụ kiện"]["item"].to_numpy()
    acc_all = items[items["type"] == "Phụ kiện"]

    pools, acc_pools = [], []
    for name, typ, pat, acc, _ in TASTES:
        pool = items[(items["type"] == typ) & occ.str.contains(pat, flags=re.I)]["item"].to_numpy()
        pools.append(pool if len(pool) >= 4 else items[items["type"] == typ]["item"].to_numpy())
        ap = acc_all[acc_all["occasion"].fillna("").str.contains(acc, flags=re.I)]["item"].to_numpy() if acc else []
        acc_pools.append(ap if len(ap) else acc_all["item"].to_numpy())

    rows, bodies, t_end = [], [], pd.Timestamp("2026-11-15")
    for k in range(a.users):
        g = k % len(TASTES)
        user = f"sim_{k + 1:04d}"
        (h0, w0, dw) = TASTES[g][4]
        h, w = float(rng.normal(h0, 5)), float(rng.normal(w0, 6))
        s = 0.6 * (w - 50)
        bust, waist, hip = (84 + s + rng.normal(0, 3), 66 + s + dw + rng.normal(0, 3), 90 + s + rng.normal(0, 3))
        bodies.append((user, round(h, 1), round(w, 1), round(bust), round(waist), round(hip), g))
        seen = set()
        for _ in range(int(rng.integers(4, 11))):
            pool = pools[g] if rng.random() < a.in_taste else mains
            cand = [i for i in pool if i not in seen] or list(pool)
            item = int(rng.choice(cand))
            seen.add(item)
            ts = t_end - pd.Timedelta(days=int(rng.integers(0, 360)))
            rows.append((user, item, ts, "rent", g))
            if len(acc_pools[g]) and rng.random() < (0.5 if TASTES[g][3] else 0.15):
                rows.append((user, int(rng.choice(acc_pools[g])), ts, "rent", g))
    sim = pd.DataFrame(rows, columns=["user", "item", "ts", "kind", "taste"])

    parts = [sim]
    if os.path.exists(a.real):
        real = pd.read_csv(a.real)
        real["taste"] = -1
        parts.insert(0, real)
    out = pd.concat(parts, ignore_index=True)
    out.to_csv(a.out, index=False)
    users_path = os.path.splitext(a.out)[0] + "_users.csv"
    pd.DataFrame(bodies, columns=["user", "height_cm", "weight_kg", "bust", "waist", "hip", "taste"]
                 ).to_csv(users_path, index=False)
    print(f"Đã ghi {len(out)} tương tác ({out['user'].nunique()} khách, {out['item'].nunique()} mẫu) -> {a.out}")
    print(f"Số đo khách mô phỏng -> {users_path}")
    for g, (name, *_, body) in enumerate(TASTES):
        print(f"  gu {g}: {name:26s} {len(pools[g]):2d} mẫu, {(sim.taste == g).sum()} lượt, "
              f"chiều cao ~{body[0]} cm, cân nặng ~{body[1]} kg, eo {body[2]:+d} cm")


if __name__ == "__main__":
    main()
