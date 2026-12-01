"""Vẽ biểu đồ từ kết quả run_experiments.py vào <run>/figures/.

  python src/plots.py --run runs/rtr

Sinh ra:
  compare_models.png   HR@10 / NDCG@10 test (sampled và full) của các mô hình chính, có thanh sai số qua seed
  learning_curves.png  train loss / val loss / val NDCG theo epoch (phát hiện overfitting)
  ablation_*.png       ảnh hưởng của số tầng, kích thước embedding, số mẫu âm
"""
import argparse
import glob
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

LABELS = {"pop": "Popularity", "gmf": "GMF", "mlp": "MLP", "mlp_f": "MLP\n+đặc trưng",
          "neumf": "NeuMF", "neumf_pre": "NeuMF\npre-train", "neumf_f": "NeuMF\n+đặc trưng"}
ABLATIONS = {
    "layers": ("Số tầng ẩn MLP", lambda n: int(n.split("_L")[1])),
    "dim": ("Kích thước embedding GMF", lambda n: int(n.split("_d")[1])),
    "neg": ("Số mẫu âm / mẫu dương", lambda n: int(n.split("_neg")[1])),
}


def compare_models(summary, out):
    main = summary[summary.group == "main"]
    if main.empty:
        return
    fig, axes = plt.subplots(1, 2, figsize=(14, 4.5))
    x = list(range(len(main)))
    for ax, prefix, title in ((axes[0], "test_", "Sampled: 1 item thật + 99 item âm"),
                              (axes[1], "test_full_", "Full: xếp hạng trên toàn bộ trang phục")):
        for off, metric in ((-0.2, "HR@10"), (0.2, "NDCG@10")):
            mean, std = main[f"{prefix}{metric}_mean"], main[f"{prefix}{metric}_std"].fillna(0)
            ax.bar([i + off for i in x], mean, width=0.4, yerr=std, capsize=3, label=metric)
            for i, v in zip(x, mean):
                ax.text(i + off, v, f"{v:.3f}", ha="center", va="bottom", fontsize=7)
        ax.set_xticks(x, [LABELS.get(n, n) for n in main["name"]], fontsize=8)
        ax.set_title(title)
        ax.grid(axis="y", alpha=0.3)
    axes[0].set_ylabel("Điểm trên tập test (trung bình ± độ lệch chuẩn)")
    axes[0].legend()
    fig.tight_layout()
    fig.savefig(os.path.join(out, "compare_models.png"), dpi=150)
    plt.close(fig)


def learning_curves(run, out):
    logs = {}
    for n in ("gmf", "mlp", "mlp_f", "neumf", "neumf_pre", "neumf_f"):
        files = sorted(glob.glob(os.path.join(run, f"{n}_s*_log.csv")))
        if files:
            logs[n] = pd.read_csv(files[0])
    if not logs:
        return
    fig, axes = plt.subplots(1, 3, figsize=(15, 4))
    for n, log in logs.items():
        label = LABELS[n].replace("\n", " ")
        axes[0].plot(log.epoch, log.train_loss, marker="o", ms=3, label=label)
        axes[1].plot(log.epoch, log.val_loss, marker="o", ms=3, label=label)
        axes[2].plot(log.epoch, log["NDCG@10"], marker="o", ms=3, label=label)
    for ax, t in zip(axes, ("Train loss (BCE)", "Validation loss (BCE)", "Validation NDCG@10")):
        ax.set_title(t)
        ax.set_xlabel("epoch")
        ax.grid(alpha=0.3)
    axes[0].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "learning_curves.png"), dpi=150)
    plt.close(fig)


def ablations(res, out):
    for group, (xlabel, parse) in ABLATIONS.items():
        g = res[res.group == group].copy()
        if g.empty:
            continue
        g["x"] = g["name"].map(parse)
        g = g.sort_values("x")
        fig, ax = plt.subplots(figsize=(6, 4))
        ax.plot(g.x, g["test_HR@10"], marker="o", label="HR@10")
        ax.plot(g.x, g["test_NDCG@10"], marker="s", label="NDCG@10")
        ax.set_xticks(g.x)
        ax.set_xlabel(xlabel)
        ax.set_ylabel("Điểm trên tập test (sampled)")
        ax.grid(alpha=0.3)
        ax.legend()
        fig.tight_layout()
        fig.savefig(os.path.join(out, f"ablation_{group}.png"), dpi=150)
        plt.close(fig)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--run", required=True)
    a = p.parse_args()
    out = os.path.join(a.run, "figures")
    os.makedirs(out, exist_ok=True)
    if os.path.exists(os.path.join(a.run, "summary.csv")):
        compare_models(pd.read_csv(os.path.join(a.run, "summary.csv")), out)
    if os.path.exists(os.path.join(a.run, "results.csv")):
        ablations(pd.read_csv(os.path.join(a.run, "results.csv")), out)
    learning_curves(a.run, out)
    print("Đã vẽ:", ", ".join(sorted(os.listdir(out))))


if __name__ == "__main__":
    main()
