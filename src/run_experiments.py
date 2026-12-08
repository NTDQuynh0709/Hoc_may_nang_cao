"""Chạy toàn bộ thí nghiệm theo quy trình công bằng, gom kết quả vào runs/<tên>/.

  python src/run_experiments.py --data rtr --path data/renttherunway_final_data.json.gz
  python src/run_experiments.py --data rtr --path ... --stages main --seeds 1   # chạy nhanh

Các bước:
  tune      dò lr x weight_decay RIÊNG cho từng mô hình, chọn theo NDCG@10 trên VALIDATION
            (Rendle et al. 2020: so sánh với baseline chưa tinh chỉnh dễ cho kết luận sai)
            -> tuning.csv, tuned.json
  main      các mô hình chính với cấu hình đã dò, chạy nhiều seed, đánh giá cả sampled và full
            -> results.csv (từng lần chạy), summary.csv (trung bình ± độ lệch chuẩn)
  ablation  số tầng ẩn / kích thước embedding / số mẫu âm (seed đầu tiên, đánh giá sampled)

Chia dữ liệu và tập ứng viên đánh giá luôn cố định (--data-seed), seed chỉ đổi khởi tạo
trọng số và lấy mẫu âm khi train, nên chênh lệch giữa các seed là do bản thân mô hình.
Sau đó vẽ biểu đồ:  python src/plots.py --run runs/<tên>
"""
import argparse
import csv
import itertools
import json
import os
import sys
import time

import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import train  # noqa: E402

TUNE_MODELS = ["gmf", "mlp", "mlp_f", "neumf", "neumf_f"]
MAIN_MODELS = ["pop", "gmf", "mlp", "mlp_f", "neumf", "neumf_pre", "neumf_f"]
LR_GRID = [0.0005, 0.001, 0.005]
WD_GRID = [0.0, 1e-5]
ABLATIONS = {
    # layers=(32,) = KHÔNG có tầng ẩn: mô hình tuyến tính (liên hệ XOR, Bài 3-4)
    "layers": ("mlp", [(f"mlp_L{n}", ["--layers", l]) for n, l in
                       [(0, "32"), (1, "32,16"), (2, "32,16,8"), (3, "64,32,16,8")]]),
    "dim": ("neumf", [(f"neumf_d{d}", ["--dim", str(d)]) for d in (8, 16, 32, 64)]),
    "neg": ("neumf", [(f"neumf_neg{k}", ["--num-neg", str(k)]) for k in (1, 2, 4, 6, 8)]),
}
METRICS = ["HR@10", "NDCG@10", "full_HR@10", "full_NDCG@10"]


def log(*a):
    print(*a, flush=True)


def run_one(argv):
    """Chạy train.main; trả None nếu dữ liệu không có đặc trưng phụ cho mô hình *_f."""
    try:
        return train.main(argv)
    except ValueError as e:
        if "đặc trưng phụ" in str(e):
            log(f"  bỏ qua: {e}")
            return None
        raise


def write_csv(path, rows):
    if rows:
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data", choices=["rtr", "costumehub"], required=True)
    p.add_argument("--path", required=True)
    p.add_argument("--run", help="thư mục kết quả (mặc định runs/<data>)")
    p.add_argument("--stages", default="tune,main,ablation")
    p.add_argument("--seeds", default="1,2,3")
    p.add_argument("--epochs", type=int, default=30)
    p.add_argument("--patience", type=int, default=3)
    p.add_argument("--min-interactions", type=int, default=3)
    p.add_argument("--data-seed", type=int, default=0)
    a = p.parse_args()

    run = a.run or os.path.join("runs", a.data)
    os.makedirs(run, exist_ok=True)
    seeds = [int(s) for s in a.seeds.split(",")]
    stages = a.stages.split(",")
    common = ["--data", a.data, "--path", a.path, "--epochs", str(a.epochs), "--patience", str(a.patience),
              "--min-interactions", str(a.min_interactions), "--data-seed", str(a.data_seed), "--quiet"]
    tuned_path = os.path.join(run, "tuned.json")

    # ------------------------------------------------------------ 1. dò siêu tham số
    if "tune" in stages:
        rows, tuned = [], {}
        for m in TUNE_MODELS:
            best = None
            for lr, wd in itertools.product(LR_GRID, WD_GRID):
                cfg = ["--lr", str(lr), "--weight-decay", str(wd)]
                r = run_one(common + ["--model", m, "--seed", str(seeds[0]), "--no-full-eval"] + cfg)
                if r is None:
                    break
                rows.append({"model": m, "lr": lr, "weight_decay": wd, "val_NDCG@10": r["val"]["NDCG@10"],
                             "val_HR@10": r["val"]["HR@10"], "best_epoch": r["best_epoch"], "seconds": r["seconds"]})
                write_csv(os.path.join(run, "tuning.csv"), rows)
                log(f"[tune] {m:8s} lr={lr:<7} wd={wd:<6} val NDCG@10 {r['val']['NDCG@10']:.4f} "
                    f"(epoch tốt nhất {r['best_epoch']}, {r['seconds']}s)")
                if best is None or r["val"]["NDCG@10"] > best[0]:
                    best = (r["val"]["NDCG@10"], cfg, r["best_epoch"])
            if best is None:
                continue
            tuned[m] = {"args": best[1], "val_NDCG@10": best[0], "best_epoch": best[2]}
            log(f"[tune] => {m}: {' '.join(best[1])}")
        with open(tuned_path, "w", encoding="utf-8") as f:
            json.dump(tuned, f, indent=2)

    tuned = json.load(open(tuned_path, encoding="utf-8")) if os.path.exists(tuned_path) else {}
    cfg_of = lambda m: tuned.get(m, {}).get("args", [])
    if not tuned and ("main" in stages or "ablation" in stages):
        log("Chưa có tuned.json: dùng siêu tham số mặc định (nên chạy bước tune trước).")

    # ------------------------------------------------------------ 2. mô hình chính, nhiều seed
    results_path = os.path.join(run, "results.csv")
    rows = pd.read_csv(results_path).to_dict("records") if os.path.exists(results_path) and "main" not in stages else []
    if "main" in stages:
        for seed in seeds:
            for name in MAIN_MODELS:
                ckpt = os.path.join(run, f"{name}_s{seed}.pt")
                if name == "neumf_pre":
                    # khởi tạo từ GMF + MLP cùng seed; fine-tune với lr nhỏ hơn (như bài báo)
                    lr = float(dict(zip(cfg_of("neumf")[::2], cfg_of("neumf")[1::2])).get("--lr", 0.001)) / 2
                    wd = dict(zip(cfg_of("neumf")[::2], cfg_of("neumf")[1::2])).get("--weight-decay", "0")
                    extra = ["--model", "neumf", "--lr", str(lr), "--weight-decay", wd,
                             "--pretrain-gmf", os.path.join(run, f"gmf_s{seed}.pt"),
                             "--pretrain-mlp", os.path.join(run, f"mlp_s{seed}.pt")]
                else:
                    extra = ["--model", name] + cfg_of(name)
                save = [] if name == "pop" else ["--save", ckpt]
                r = run_one(common + extra + save + ["--seed", str(seed)])
                if r is None:
                    continue
                rows.append({"group": "main", "name": name, "seed": seed,
                             **{f"test_{k}": r["test"][k] for k in METRICS},
                             "epochs": r["epochs"], "best_epoch": r["best_epoch"], "params": r["params"],
                             "seconds": r["seconds"], "args": " ".join(extra[2:])})
                write_csv(results_path, rows)
                log(f"[main] seed {seed} {name:9s} HR@10 {r['test']['HR@10']:.4f} NDCG@10 {r['test']['NDCG@10']:.4f}"
                    f" | full HR@10 {r['test']['full_HR@10']:.4f} NDCG@10 {r['test']['full_NDCG@10']:.4f}"
                    f" ({r['seconds']}s)")

    # ------------------------------------------------------------ 3. ablation
    if "ablation" in stages:
        rows = [r for r in rows if r["group"] == "main"]
        for group, (base, variants) in ABLATIONS.items():
            for name, extra in variants:
                args = ["--model", base] + cfg_of(base) + extra
                r = run_one(common + args + ["--seed", str(seeds[0]), "--no-full-eval"])
                rows.append({"group": group, "name": name, "seed": seeds[0],
                             **{f"test_{k}": r["test"].get(k, float("nan")) for k in METRICS},
                             "epochs": r["epochs"], "best_epoch": r["best_epoch"], "params": r["params"],
                             "seconds": r["seconds"], "args": " ".join(args[2:])})
                write_csv(results_path, rows)
                log(f"[{group}] {name:11s} HR@10 {r['test']['HR@10']:.4f} NDCG@10 {r['test']['NDCG@10']:.4f}"
                    f" ({r['seconds']}s)")

    # ------------------------------------------------------------ tổng hợp
    if os.path.exists(results_path):
        res = pd.read_csv(results_path)
        cols = [f"test_{k}" for k in METRICS]
        summary = res.groupby(["group", "name"], sort=False)[cols].agg(["mean", "std", "count"])
        summary.columns = [f"{c}_{s}" for c, s in summary.columns]
        summary.reset_index().to_csv(os.path.join(run, "summary.csv"), index=False)
        log("\nTổng hợp (trung bình ± độ lệch chuẩn qua các seed):")
        for (g, n), r in summary.iterrows():
            log(f"  {g:7s} {n:11s} " + "  ".join(
                f"{k} {r[f'test_{k}_mean']:.4f}±{(r[f'test_{k}_std'] if r[f'test_{k}_count'] > 1 else 0):.4f}"
                for k in METRICS if pd.notna(r[f"test_{k}_mean"])))


if __name__ == "__main__":
    main()
