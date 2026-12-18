"""Thí nghiệm cho báo cáo (vài phút): chọn số tầng ẩn theo VALIDATION, rồi so sánh trên TEST.

  python src/experiments.py      # ghi runs/experiments.csv, runs/experiments_summary.csv, runs/figures/*.png
                                 # và train lại mô hình web runs/web_content.pt theo kiến trúc được chọn

Mỗi mô hình chạy 5 seed (5 cách chia khách khác nhau), báo cáo trung bình ± độ lệch chuẩn.
  1. Chọn kiến trúc: không tầng ẩn (hồi quy logistic) / MLP 1 tầng ẩn (16) / MLP 3 tầng ẩn (32-16-8)
     -> quy tắc một độ lệch chuẩn: lấy MLP đơn giản nhất có validation loss không kém quá 1 độ lệch chuẩn
        so với MLP tốt nhất (tập test không tham gia việc chọn).
  2. Hai câu hỏi của đề tài, trả lời trên tập test:
       - Cần MLP không?        so sánh MLP với mô hình không tầng ẩn (tuyến tính)
       - Cần số đo cơ thể không? so sánh MLP với chính nó khi bỏ số đo (vector khách toàn 0)
     Mốc chung: gợi ý phổ biến (mọi khách nhận cùng danh sách mẫu được thuê nhiều nhất).
"""
import argparse
import os
import sys
import tempfile

import numpy as np
import pandas as pd
import torch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data as D  # noqa: E402
import train  # noqa: E402

ARCHS = [("Không tầng ẩn (hồi quy logistic)", ""), ("MLP 1 tầng ẩn (16)", "16"), ("MLP 3 tầng ẩn (32-16-8)", "32,16,8")]
POP = "Gợi ý phổ biến"

# màu mặc định đã kiểm định (xanh dương, cam); chữ dùng màu chữ, không dùng màu dữ liệu
BLUE, ORANGE, INK, INK2, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e6e6e6"


def run(args, seeds, tmp):
    return [dict(seed=s, **{k: v for k, v in r.items() if k != "history"})
            for s in seeds for r in [train.main(args + ["--seed", str(s), "--save", tmp, "--quiet"])]]


def summarize(name, rows, key="MLP"):
    rec = [r[key]["Recall@10"] for r in rows]
    nd = [r[key]["NDCG@10"] for r in rows]
    val = [r["val_loss"] for r in rows] if key == "MLP" else [np.nan]
    return {"model": name, "val_loss": np.mean(val), "val_loss_std": np.std(val, ddof=1) if len(val) > 1 else np.nan,
            "recall": np.mean(rec), "recall_std": np.std(rec, ddof=1), "ndcg": np.mean(nd), "ndcg_std": np.std(nd, ddof=1),
            "params": rows[0]["n_params"] if key == "MLP" else 0}


def style(ax):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(INK2)
    ax.tick_params(colors=INK2, labelsize=10)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def plot_loss(ck_path, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ck = torch.load(ck_path, map_location="cpu", weights_only=False)
    h = np.array(ck["history"])
    best = ck["config"]["best_epoch"]
    fig, ax = plt.subplots(figsize=(7.5, 4.2), dpi=200)
    style(ax)
    ax.plot(h[:, 0], h[:, 1], color=BLUE, lw=2, marker="o", ms=4, label="Train loss")
    ax.plot(h[:, 0], h[:, 2], color=ORANGE, lw=2, marker="o", ms=4, label="Validation loss")
    ax.axvline(best, color=INK2, lw=1, ls="--")
    ax.annotate(f"epoch {best}: validation loss nhỏ nhất\n→ giữ trọng số tại đây", xy=(best, h[best - 1, 2]),
                xytext=(best + 0.8, (h[:, 1:].max() + h[best - 1, 2]) / 2), color=INK, fontsize=9.5,
                arrowprops=dict(arrowstyle="->", color=INK2, lw=1))
    ax.set_xlabel("Epoch", color=INK)
    ax.set_ylabel("Binary cross-entropy", color=INK)
    ax.set_xticks(h[:, 0])
    ax.legend(frameon=False, fontsize=9.5, loc="lower left", labelcolor=INK)
    fig.tight_layout()
    fig.savefig(out)
    plt.close(fig)


def plot_compare(s, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    labels = [m.replace(" (", "\n(").replace(", ", ",\n") for m in s["model"]]
    x = np.arange(len(s))
    w = 0.36
    fig, ax = plt.subplots(figsize=(8.4, 4.4), dpi=200)
    style(ax)
    for off, col, name, color in ((-w / 2, "recall", "Recall@10", BLUE), (w / 2, "ndcg", "NDCG@10", ORANGE)):
        bars = ax.bar(x + off, s[col], w - 0.03, yerr=s[f"{col}_std"], color=color, label=name,
                      error_kw=dict(ecolor=INK2, lw=1, capsize=3))
        for b, v in zip(bars, s[col]):
            ax.text(b.get_x() + b.get_width() / 2, 0.008, f"{v:.3f}".replace(".", ","), ha="center", va="bottom",
                    fontsize=8, color="white", rotation=90)
    ax.set_xticks(x, labels, fontsize=8.5, color=INK)
    ax.set_ylabel("Điểm trên tập test (cao hơn là tốt hơn)", color=INK)
    ax.set_ylim(0, max(s["recall"].max(), s["ndcg"].max()) * 1.25)
    ax.legend(frameon=False, fontsize=9.5, loc="upper left", labelcolor=INK)
    fig.tight_layout()
    fig.savefig(out)
    plt.close(fig)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--seeds", type=int, default=5)
    p.add_argument("--out", default=os.path.join(D.ROOT, "runs"))
    a = p.parse_args()
    seeds = range(a.seeds)
    os.makedirs(os.path.join(a.out, "figures"), exist_ok=True)
    tmp = os.path.join(tempfile.mkdtemp(prefix="exp_"), "m.pt")

    # 1. chọn kiến trúc theo validation
    rows, raw = [], []
    for name, hidden in ARCHS:
        r = run(["--hidden", hidden], seeds, tmp)
        raw += [{"model": name, **x} for x in r]
        rows.append(summarize(name, r))
        print(f"{name:34s} val_loss {rows[-1]['val_loss']:.4f} ± {rows[-1]['val_loss_std']:.4f}   "
              f"test Recall@10 {rows[-1]['recall']:.3f} ± {rows[-1]['recall_std']:.3f}")
    # quy tắc một độ lệch chuẩn: trong các MLP, chọn mạng ít tầng nhất có validation loss
    # không kém quá 1 độ lệch chuẩn so với mạng tốt nhất (ARCHS xếp từ đơn giản đến phức tạp)
    mlps = range(1, len(ARCHS))
    best = min(mlps, key=lambda i: rows[i]["val_loss"])
    limit = rows[best]["val_loss"] + rows[best]["val_loss_std"]
    pick = next(i for i in mlps if rows[i]["val_loss"] <= limit)
    chosen_name, chosen_hidden = ARCHS[pick]
    print(f"=> Chọn {chosen_name} (đơn giản nhất trong khoảng validation loss ≤ {limit:.4f})")

    # 2. mốc so sánh: bỏ số đo, gợi ý phổ biến
    nb = run(["--hidden", chosen_hidden, "--no-body"], seeds, tmp)
    raw += [{"model": chosen_name + ", bỏ số đo", **x} for x in nb]
    nb_row = summarize(chosen_name.split(" (")[0] + ", bỏ số đo", nb)
    pop_row = summarize(POP, nb, key="Phổ biến")
    summary = pd.DataFrame([pop_row] + rows + [nb_row])
    summary["chosen"] = summary["model"].eq(chosen_name)
    pd.DataFrame(raw).drop(columns=["MLP", "Phổ biến"]).to_csv(os.path.join(a.out, "experiments.csv"), index=False)
    summary.to_csv(os.path.join(a.out, "experiments_summary.csv"), index=False)
    print(summary[["model", "val_loss", "recall", "recall_std", "ndcg", "ndcg_std"]].round(3).to_string(index=False))

    # 3. mô hình web (seed 0) theo kiến trúc được chọn + hình
    train.main(["--hidden", chosen_hidden, "--seed", "0", "--quiet"])
    plot_loss(os.path.join(D.ROOT, "runs", "web_content.pt"), os.path.join(a.out, "figures", "loss.png"))
    plot_compare(summary, os.path.join(a.out, "figures", "so_sanh.png"))
    print("Đã ghi", a.out, "và train lại runs/web_content.pt")


if __name__ == "__main__":
    main()
