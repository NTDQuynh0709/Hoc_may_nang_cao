"""Gợi ý cho KHÁCH MỚI (chưa có trong dữ liệu train) bằng fold-in.

Khách mới chỉ cho biết vài mẫu mình thích. Mô hình NeuMF đã train được GIỮ NGUYÊN; ta chỉ học
vector embedding của khách mới (nhánh GMF p_u và nhánh MLP p'_u) bằng chính hàm mất mát BCE:
mẫu thích = nhãn 1, mẫu lấy ngẫu nhiên = nhãn 0, lan truyền ngược chỉ tới 2 vector này, tối ưu Adam.
Khởi tạo bằng vector trung bình của mọi khách (khách "điển hình"), thêm điều chuẩn L2 kéo về đó.

Đánh giá (giấu hẳn một phần khách khỏi lúc train, mỗi khách cho biết k mẫu đầu, đoán phần còn lại):
  python src/foldin.py --eval --path data/costumehub_sim.csv
"""
import argparse
import csv
import os
import sys
import tempfile

import numpy as np
import pandas as pd
import torch
from torch import nn

sys.path.insert(0, os.path.dirname(__file__))
from model import NeuMF  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _check(model):
    if not isinstance(model, NeuMF):
        raise ValueError("fold-in cần mô hình NeuMF (neumf hoặc neumf_f).")
    if model.mlp.user_side is not None:
        raise ValueError("Mô hình dùng đặc trưng khách; fold-in hiện chỉ hỗ trợ đặc trưng trang phục.")


def score_with_user(model, pg, pm, items):
    """Logit của khách (vector pg, pm) với danh sách item: cùng công thức NeuMF (2.7)."""
    g = pg.unsqueeze(0) * model.gmf.item(items)
    parts = [pm.unsqueeze(0).expand(len(items), -1), model.mlp.item(items)]
    if model.mlp.item_side is not None:
        parts.append(model.mlp.item_side(items))
    h = model.mlp.tower(torch.cat(parts, dim=-1))
    return model.out(torch.cat([g, h], dim=-1)).squeeze(-1)


def fold_in(model, liked, n_items, steps=150, lr=0.05, num_neg=4, l2=1e-3, seed=0):
    """Học vector cho khách mới từ danh sách item (chỉ số nội bộ) khách thích. Trả về (pg, pm)."""
    _check(model)
    model.eval()
    for prm in model.parameters():
        prm.requires_grad_(False)
    g0 = model.gmf.user.weight.mean(0)
    m0 = model.mlp.user.weight.mean(0)
    pg, pm = g0.clone().requires_grad_(True), m0.clone().requires_grad_(True)
    opt = torch.optim.Adam([pg, pm], lr=lr)
    bce = nn.BCEWithLogitsLoss()
    gen = torch.Generator().manual_seed(seed)
    liked_t = torch.as_tensor(sorted(liked), dtype=torch.long)
    mask = torch.ones(n_items, dtype=torch.bool)
    mask[liked_t] = False
    pool = torch.nonzero(mask).squeeze(1)
    for _ in range(steps):
        neg = pool[torch.randint(len(pool), (len(liked_t) * num_neg,), generator=gen)]
        items = torch.cat([liked_t, neg])
        y = torch.cat([torch.ones(len(liked_t)), torch.zeros(len(neg))])
        loss = bce(score_with_user(model, pg, pm, items), y) + l2 * ((pg - g0).pow(2).sum() + (pm - m0).pow(2).sum())
        opt.zero_grad()
        loss.backward()
        opt.step()
    return pg.detach(), pm.detach()


def probs_for(model, liked, n_items, **kw):
    """Xác suất thích của khách mới với MỌI item (fold-in rồi chấm điểm)."""
    pg, pm = fold_in(model, liked, n_items, **kw)       # cần gradient: không bọc no_grad
    with torch.no_grad():
        return torch.sigmoid(score_with_user(model, pg, pm, torch.arange(n_items))).numpy()


def recommend(model, liked, n_items, k=10, candidates=None, **kw):
    """Top-k (chỉ số nội bộ, xác suất) cho khách mới, bỏ các mẫu đã chọn.
    candidates: chỉ xếp hạng trong tập này (ví dụ chỉ trang phục chính, hoặc chỉ phụ kiện)."""
    prob = probs_for(model, liked, n_items, **kw)
    prob[list(liked)] = -1
    if candidates is not None:
        keep = np.zeros(n_items, dtype=bool)
        keep[list(candidates)] = True
        prob[~keep] = -1
    top = [i for i in np.argsort(-prob)[:k] if prob[i] >= 0]
    return [(int(i), float(prob[i])) for i in top]


def outfit(model, liked, main_item, accessories, n_items, k=2, **kw):
    """Phối đồ: coi như khách đã chọn main_item, fold-in lại, rồi xếp hạng RIÊNG nhóm phụ kiện.
    Kết quả phụ thuộc cả gu của khách lẫn món chính (học từ các lượt thuê kèm trong dữ liệu)."""
    return recommend(model, set(liked) | {main_item}, n_items, k=k, candidates=accessories, **kw)


# ------------------------------------------------------------------------ đánh giá

def evaluate(path, holdout=0.2, ks=(1, 3, 5), seed=0, train_args=None):
    import train
    from train import load_checkpoint
    df = pd.read_csv(path)
    df["user"] = df["user"].astype(str)
    rng = np.random.default_rng(seed)
    users = df.loc[df.groupby("user")["item"].transform("nunique") >= max(ks) + 2, "user"].unique()
    test_users = set(rng.choice(users, size=int(len(users) * holdout), replace=False))
    tmp = tempfile.mkdtemp(prefix="foldin_")
    train_csv = os.path.join(tmp, "train.csv")
    df[~df["user"].isin(test_users)].to_csv(train_csv, index=False)
    items_src = os.path.join(os.path.dirname(os.path.abspath(path)), "costumehub_items.csv")
    if os.path.exists(items_src):
        pd.read_csv(items_src).to_csv(os.path.join(tmp, "costumehub_items.csv"), index=False)
    ckpt = os.path.join(tmp, "model.pt")
    train.main(["--data", "costumehub", "--path", train_csv, "--full", "--save", ckpt, "--quiet",
                "--min-interactions", "2"] + (train_args or []))
    model, ck = load_checkpoint(ckpt)
    index = {str(it): i for i, it in enumerate(ck["item_ids"])}
    pop = np.array(ck["item_pop"], dtype=float)

    rows = []
    for k in ks:
        res = {"model": [], "pop": []}
        for u in sorted(test_users):
            hist = df[df["user"] == u].sort_values("ts").drop_duplicates("item")
            idx = [index[str(i)] for i in hist["item"] if str(i) in index]
            liked, targets = idx[:k], set(idx[k:])
            if not targets:
                continue
            recs = [i for i, _ in recommend(model, set(liked), ck["n_items"], k=10, seed=seed)]
            p = pop.copy()
            p[liked] = -1
            for name, top in (("model", recs), ("pop", list(np.argsort(-p)[:10]))):
                hits = [1 if i in targets else 0 for i in top]
                dcg = sum(h / np.log2(r + 2) for r, h in enumerate(hits))
                idcg = sum(1 / np.log2(r + 2) for r in range(min(10, len(targets))))
                res[name].append((sum(hits) / min(10, len(targets)), dcg / idcg))
        for name, v in res.items():
            v = np.array(v)
            rows.append({"k_liked": k, "method": name, "users": len(v),
                         "Recall@10": v[:, 0].mean(), "NDCG@10": v[:, 1].mean()})
            print(f"k={k} {name:5s} Recall@10 {v[:, 0].mean():.4f}  NDCG@10 {v[:, 1].mean():.4f}  ({len(v)} khách)",
                  flush=True)
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--eval", action="store_true", required=True)
    p.add_argument("--path", default=os.path.join(ROOT, "data", "costumehub_sim.csv"))
    p.add_argument("--out", default=os.path.join(ROOT, "runs", "costumehub", "foldin_eval.csv"))
    p.add_argument("--holdout", type=float, default=0.2)
    p.add_argument("--seed", type=int, default=0)
    a = p.parse_args()
    rows = evaluate(a.path, a.holdout, seed=a.seed,
                    train_args=["--model", "neumf_f", "--epochs", "10", "--lr", "0.005", "--weight-decay", "1e-5"])
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print("Đã ghi", a.out)


if __name__ == "__main__":
    main()
