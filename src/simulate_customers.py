"""Sinh khách mô phỏng có "gu" từ danh sách sản phẩm CostumeHub (không ghi gì vào CostumeHub).

Lọc cộng tác cần nhiều khách có lịch sử, trong khi website demo chỉ có 1 khách thật. Script tạo khách
mô phỏng theo nhóm gu (loại trang phục + dịp mặc), mỗi khách 4–10 lượt thuê (85% đúng gu, 15% ngẫu
nhiên), phụ kiện thuê kèm theo gu, rồi gộp với lịch sử thật.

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

# nhóm gu = loại + biểu thức dịp mặc; acc = phụ kiện hay thuê kèm
TASTES = [
    ("Áo dài cưới hỏi", "Áo dài", r"cưới|ăn hỏi", r"cưới|tiệc"),
    ("Áo dài kỷ yếu", "Áo dài", r"kỷ yếu|tốt nghiệp", None),
    ("Áo dài Tết, lễ hội", "Áo dài", r"tết|lễ hội", None),
    ("Áo dài chụp ảnh, du lịch", "Áo dài", r"chụp ảnh|du lịch", r"chụp ảnh"),
    ("Váy dạ tiệc, sự kiện", "Váy tiệc", r"dạ tiệc|sự kiện", r"tiệc|sự kiện"),
    ("Váy chụp ảnh, du lịch", "Váy tiệc", r"chụp ảnh|du lịch", r"chụp ảnh"),
    ("Váy dự cưới", "Váy tiệc", r"cưới", r"tiệc"),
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
    for name, typ, pat, acc in TASTES:
        pool = items[(items["type"] == typ) & occ.str.contains(pat, flags=re.I)]["item"].to_numpy()
        pools.append(pool if len(pool) >= 4 else items[items["type"] == typ]["item"].to_numpy())
        ap = acc_all[acc_all["occasion"].fillna("").str.contains(acc, flags=re.I)]["item"].to_numpy() if acc else []
        acc_pools.append(ap if len(ap) else acc_all["item"].to_numpy())

    rows, t_end = [], pd.Timestamp("2026-11-15")
    for k in range(a.users):
        g = k % len(TASTES)
        user = f"sim_{k + 1:04d}"
        seen = set()
        for _ in range(int(rng.integers(4, 11))):
            pool = pools[g] if rng.random() < a.in_taste else mains
            cand = [i for i in pool if i not in seen] or list(pool)
            item = int(rng.choice(cand))
            seen.add(item)
            ts = t_end - pd.Timedelta(days=int(rng.integers(0, 360)))
            rows.append((user, item, ts, "rent", g))
            if rng.random() < (0.5 if TASTES[g][3] else 0.15):
                rows.append((user, int(rng.choice(acc_pools[g])), ts, "rent", g))
    sim = pd.DataFrame(rows, columns=["user", "item", "ts", "kind", "taste"])

    parts = [sim]
    if os.path.exists(a.real):
        real = pd.read_csv(a.real)
        real["taste"] = -1
        parts.insert(0, real)
    out = pd.concat(parts, ignore_index=True)
    out.to_csv(a.out, index=False)
    print(f"Đã ghi {len(out)} tương tác ({out['user'].nunique()} khách, {out['item'].nunique()} mẫu) -> {a.out}")
    for g, (name, *_ ) in enumerate(TASTES):
        print(f"  gu {g}: {name:26s} {len(pools[g]):2d} mẫu, {(sim.taste == g).sum()} lượt")


if __name__ == "__main__":
    main()
