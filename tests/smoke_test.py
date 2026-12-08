"""Kiểm tra nhanh toàn bộ quy trình trên dữ liệu giả có quy luật (không cần tải dữ liệu thật).

Khách chia thành các "gu"; mỗi gu thường thuê một loại trang phục, đôi khi thuê ngẫu nhiên.
Loại trang phục được ghi trong costumehub_items.csv (đặc trưng phụ).
Kiểm tra:
  - mọi mô hình học được quy luật (thắng hẳn baseline phổ biến) -> bắt lỗi kiểu ReLU chết
  - mô hình có đặc trưng phụ chạy được, checkpoint nạp lại được
  - đánh giá full nằm trong [0, 1] và không cao hơn sampled
  - --full train trên toàn bộ dữ liệu; fold-in cho khách mới học đúng gu từ vài mẫu đã chọn
  - run_experiments.py (nhiều seed) + plots.py chạy hết

  .venv\\Scripts\\python tests/smoke_test.py
"""
import os
import subprocess
import sys
import tempfile

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))


def make_synthetic(folder, n_users=600, n_items=300, n_groups=6, seed=0):
    rng = np.random.default_rng(seed)
    group_items = np.array_split(rng.permutation(n_items), n_groups)
    rows, t0 = [], pd.Timestamp("2025-01-01")
    for u in range(n_users):
        g = u % n_groups
        for _ in range(int(rng.integers(5, 15))):
            pool = group_items[g] if rng.random() < 0.85 else np.arange(n_items)
            rows.append((u + 1, int(rng.choice(pool)) + 1, t0 + pd.Timedelta(days=int(rng.integers(365))), "rent"))
    path = os.path.join(folder, "interactions.csv")
    pd.DataFrame(rows, columns=["user", "item", "ts", "kind"]).to_csv(path, index=False)
    item_group = {int(i) + 1: g for g, items in enumerate(group_items) for i in items}
    pd.DataFrame({"item": list(item_group), "type": [f"loai{g}" for g in item_group.values()],
                  "occasion": "", "price": rng.integers(100, 500, len(item_group)) * 1000}
                 ).to_csv(os.path.join(folder, "costumehub_items.csv"), index=False)
    return path


def run(*args):
    out = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                         env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    if out.returncode:
        print(out.stdout, out.stderr)
        raise SystemExit(f"Lỗi khi chạy: {' '.join(args)}")
    return out.stdout


def test_metrics(stdout):
    line = [l for l in stdout.splitlines() if l.startswith("test")][-1]
    return eval(line[len("test "):])


def main():
    tmp = tempfile.mkdtemp(prefix="ncf_smoke_")
    csv_path = make_synthetic(tmp)
    common = ["src/train.py", "--data", "costumehub", "--path", csv_path, "--epochs", "20", "--patience", "5"]
    ck = lambda n: os.path.join(tmp, f"{n}.pt")

    res = {"pop": test_metrics(run(*common, "--model", "pop"))}
    for m in ("gmf", "mlp", "neumf", "mlp_f", "neumf_f"):
        res[m] = test_metrics(run(*common, "--model", m, "--save", ck(m)))
    res["neumf_pre"] = test_metrics(run(*common, "--model", "neumf", "--lr", "0.0005", "--pretrain-gmf", ck("gmf"),
                                        "--pretrain-mlp", ck("mlp"), "--save", ck("neumf_pre")))
    print(f"{'':10s} {'HR@10':>7s} {'full_HR@10':>11s}")
    for k, v in res.items():
        print(f"{k:10s} {v['HR@10']:7.4f} {v['full_HR@10']:11.4f}")
        assert 0 <= v["full_HR@10"] <= v["HR@10"] + 1e-9 <= 1 + 1e-9, f"{k}: full phải <= sampled"
    for m in ("gmf", "mlp", "neumf", "neumf_pre", "mlp_f", "neumf_f"):
        assert res[m]["HR@10"] > res["pop"]["HR@10"] + 0.2, f"{m} không học được quy luật"

    # mô hình cho web: train trên toàn bộ dữ liệu
    run(*common, "--model", "neumf_f", "--full", "--epochs", "5", "--save", ck("web"))
    from train import load_checkpoint
    _, ckpt = load_checkpoint(ck("web"))
    n_all = pd.read_csv(csv_path).drop_duplicates(["user", "item"]).shape[0]
    assert ckpt["full"] and sum(len(s) for s in ckpt["seen"]) == n_all, "--full phải dùng hết dữ liệu"

    # fold-in cho khách mới: chọn 5 mẫu của 1 gu -> top 10 phải chủ yếu thuộc gu đó
    from foldin import recommend
    model, _ = load_checkpoint(ck("web"))
    items = pd.read_csv(os.path.join(tmp, "costumehub_items.csv")).set_index("item")["type"]
    index = {int(it): i for i, it in enumerate(ckpt["item_ids"])}
    group0 = [it for it, t in items.items() if t == "loai0"]
    liked = {index[it] for it in group0[:5]}
    top = [ckpt["item_ids"][i] for i, _ in recommend(model, liked, ckpt["n_items"], k=10)]
    same = sum(items[int(t)] == "loai0" for t in top)
    print(f"fold-in: {same}/10 gợi ý cùng gu với 5 mẫu đã chọn")
    assert same >= 6 and not set(top) & set(group0[:5]), "fold-in không học được gu khách mới"

    # quy trình thí nghiệm nhiều seed + biểu đồ
    run_dir = os.path.join(tmp, "exp")
    run("src/run_experiments.py", "--data", "costumehub", "--path", csv_path, "--run", run_dir,
        "--stages", "main", "--seeds", "1,2", "--epochs", "4")
    summary = pd.read_csv(os.path.join(run_dir, "summary.csv"))
    assert (summary["test_HR@10_count"] == 2).all(), "mỗi mô hình phải có đủ 2 seed"
    out = run("src/plots.py", "--run", run_dir)
    assert "compare_models.png" in out and "learning_curves.png" in out
    print("OK: mọi kiểm tra đều qua. Thư mục tạm:", tmp)


if __name__ == "__main__":
    main()
