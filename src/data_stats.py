"""Thống kê dữ liệu: độ thưa, số tương tác mỗi khách, độ phổ biến trang phục (đuôi dài).
Giải thích lý do chọn --min-interactions và vì sao baseline phổ biến mạnh.

  python src/data_stats.py --data rtr --path data/renttherunway_final_data.json.gz --out runs/rtr
"""
import argparse
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, os.path.dirname(__file__))
import data as D  # noqa: E402


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data", choices=["rtr", "costumehub"], required=True)
    p.add_argument("--path", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--min-interactions", type=int, default=3)
    a = p.parse_args()

    df, user_meta, item_meta = D.load(a.data, a.path)
    df = df.drop_duplicates(["user", "item"])
    per_user = df.groupby("user").size()
    per_item = df.groupby("item").size().sort_values(ascending=False)
    ds = D.prepare(df, a.min_interactions, 0, user_meta, item_meta)

    top10 = per_item.head(max(1, len(per_item) // 10)).sum() / per_item.sum()
    stats = {
        "tuong_tac": int(len(df)), "khach": int(per_user.size), "trang_phuc": int(per_item.size),
        "do_thua": float(1 - len(df) / (per_user.size * per_item.size)),
        "tuong_tac_moi_khach_trung_vi": float(per_user.median()),
        **{f"ti_le_khach_co_>={k}_luot": float((per_user >= k).mean()) for k in (1, 2, 3, 5, 10)},
        "ti_le_luot_thue_cua_10%_trang_phuc_pho_bien_nhat": float(top10),
        "sau_khi_loc": {"min_interactions": a.min_interactions, "khach": ds.n_users, "trang_phuc": ds.n_items,
                        "train": int(len(ds.train)), "val": int(len(ds.val)), "test": int(len(ds.test))},
        "dac_trung_khach": ds.user_feat.names if ds.user_feat else [],
        "dac_trung_trang_phuc": ds.item_feat.names if ds.item_feat else [],
    }
    os.makedirs(os.path.join(a.out, "figures"), exist_ok=True)
    with open(os.path.join(a.out, "data_stats.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)

    fig, axes = plt.subplots(1, 2, figsize=(12, 4))
    counts = per_user.value_counts().sort_index()
    axes[0].bar(counts.index[:15], counts.values[:15])
    axes[0].axvline(a.min_interactions - 0.5, color="red", ls="--", label=f"ngưỡng lọc = {a.min_interactions}")
    axes[0].set_yscale("log")
    axes[0].set_xlabel("Số lượt thuê của một khách")
    axes[0].set_ylabel("Số khách (thang log)")
    axes[0].set_title("Phần lớn khách chỉ thuê 1–2 lần")
    axes[0].legend()
    axes[1].plot(np.arange(1, len(per_item) + 1), per_item.values)
    axes[1].set_xscale("log")
    axes[1].set_yscale("log")
    axes[1].set_xlabel("Thứ hạng trang phục theo độ phổ biến")
    axes[1].set_ylabel("Số lượt thuê")
    axes[1].set_title(f"Đuôi dài: 10% mẫu phổ biến nhất chiếm {top10:.0%} lượt thuê")
    for ax in axes:
        ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(a.out, "figures", "data_stats.png"), dpi=150)
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
