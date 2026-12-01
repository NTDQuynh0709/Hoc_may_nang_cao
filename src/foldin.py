"""Gợi ý cho KHÁCH MỚI (chưa có trong dữ liệu train) bằng fold-in, có dùng số đo / dáng người.

Khách mới cho biết chiều cao, cân nặng (-> dáng người) và vài mẫu mình thích (có thể không chọn mẫu nào).
Mô hình NeuMF đã train được GIỮ NGUYÊN; ta chỉ học vector embedding của khách mới (nhánh GMF p_u và
nhánh MLP p'_u) bằng chính hàm mất mát BCE: mẫu thích = nhãn 1, mẫu ngẫu nhiên = nhãn 0, lan truyền
ngược chỉ tới 2 vector này, tối ưu Adam. Khởi tạo bằng vector trung bình của mọi khách, điều chuẩn L2 kéo
về đó. Số đo đi vào nhánh MLP qua đặc trưng khách (mô hình neumf_f), nên dù chưa chọn mẫu nào gợi ý
vẫn thay đổi theo dáng người.

Đánh giá (giấu hẳn 20% khách khỏi lúc train, mỗi khách cho biết số đo + k mẫu đầu, đoán phần còn lại):
  python src/foldin.py --eval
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
import data as D  # noqa: E402
from model import NeuMF  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def user_vector(model, ckpt, height_cm=None, weight_kg=None, bust=None, waist=None, hip=None):
    """Vector đặc trưng khách (số đo -> dáng người) cho nhánh MLP; None nếu mô hình không dùng số đo."""
    if model.mlp.user_side is None:
        return None
    enc = ckpt["feat_spec"]["user"]["encoder"]
    codes, nums = D.encode_raw(enc, D.body_profile(height_cm, weight_kg, bust, waist, hip))
    with torch.no_grad():
        return model.mlp.user_side.vector(codes, nums)


def score_with_user(model, pg, pm, items, xu=None):
    """Logit của khách (vector pg, pm, đặc trưng xu) với các item: cùng công thức NeuMF."""
    g = pg.unsqueeze(0) * model.gmf.item(items)
    parts = [pm.unsqueeze(0).expand(len(items), -1), model.mlp.item(items)]
    if model.mlp.user_side is not None:
        parts.append(xu.unsqueeze(0).expand(len(items), -1))
    if model.mlp.item_side is not None:
        parts.append(model.mlp.item_side(items))
    h = model.mlp.tower(torch.cat(parts, dim=-1))
    return model.out(torch.cat([g, h], dim=-1)).squeeze(-1)


def fold_in(model, liked, n_items, xu=None, steps=150, lr=0.05, num_neg=4, l2=1e-3, seed=0):
    """Học vector cho khách mới từ các item (chỉ số nội bộ) khách thích. Trả về (pg, pm)."""
    if not isinstance(model, NeuMF):
        raise ValueError("fold-in cần mô hình NeuMF (neumf hoặc neumf_f).")
    model.eval()
    for prm in model.parameters():
        prm.requires_grad_(False)
    g0 = model.gmf.user.weight.mean(0)
    m0 = model.mlp.user.weight.mean(0)
    if not liked:                       # chưa chọn mẫu nào: khách "điển hình" + số đo
        return g0, m0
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
        loss = bce(score_with_user(model, pg, pm, items, xu), y) \
            + l2 * ((pg - g0).pow(2).sum() + (pm - m0).pow(2).sum())
        opt.zero_grad()
        loss.backward()
        opt.step()
    return pg.detach(), pm.detach()


def probs_for(model, liked, n_items, xu=None, **kw):
    """Xác suất thích của khách mới với MỌI item."""
    pg, pm = fold_in(model, liked, n_items, xu=xu, **kw)      # cần gradient: không bọc no_grad
    with torch.no_grad():
        return torch.sigmoid(score_with_user(model, pg, pm, torch.arange(n_items), xu)).numpy()


def recommend(model, liked, n_items, k=10, candidates=None, xu=None, **kw):
    """Top-k (chỉ số nội bộ, xác suất), bỏ các mẫu đã chọn; candidates: chỉ xếp hạng trong tập này."""
    prob = probs_for(model, liked, n_items, xu=xu, **kw)
    prob[list(liked)] = -1
    if candidates is not None:
        keep = np.zeros(n_items, dtype=bool)
        keep[list(candidates)] = True
        prob[~keep] = -1
    top = [i for i in np.argsort(-prob)[:k] if prob[i] >= 0]
    return [(int(i), float(prob[i])) for i in top]


def outfit(model, liked, main_item, accessories, n_items, k=2, xu=None, **kw):
    """Phối đồ: coi như khách đã chọn main_item, fold-in lại, rồi xếp hạng RIÊNG nhóm phụ kiện."""
    return recommend(model, set(liked) | {main_item}, n_items, k=k, candidates=accessories, xu=xu, **kw)


# ------------------------------------------------------------------------ đánh giá

def _metrics(top, targets):
    hits = [1 if i in targets else 0 for i in top]
    dcg = sum(h / np.log2(r + 2) for r, h in enumerate(hits))
    idcg = sum(1 / np.log2(r + 2) for r in range(min(10, len(targets))))
    return sum(hits) / min(10, len(targets)), dcg / idcg


def evaluate(path, holdout=0.2, ks=(0, 1, 3, 5), seed=0, train_args=None):
    import train
    from train import load_checkpoint
    df = pd.read_csv(path)
    df["user"] = df["user"].astype(str)
    users_csv = os.path.splitext(path)[0] + "_users.csv"
    body = pd.read_csv(users_csv).assign(user=lambda d: d["user"].astype(str)).set_index("user")
    rng = np.random.default_rng(seed)
    cand = [u for u in df.loc[df.groupby("user")["item"].transform("nunique") >= max(ks) + 2, "user"].unique()
            if u in body.index]
    test_users = set(rng.choice(cand, size=int(len(cand) * holdout), replace=False))

    tmp = tempfile.mkdtemp(prefix="foldin_")
    base = os.path.join(tmp, "train")
    df[~df["user"].isin(test_users)].to_csv(base + ".csv", index=False)
    body[~body.index.isin(test_users)].reset_index().to_csv(base + "_users.csv", index=False)
    items_src = os.path.join(os.path.dirname(os.path.abspath(path)), "costumehub_items.csv")
    pd.read_csv(items_src).to_csv(os.path.join(tmp, "costumehub_items.csv"), index=False)

    models = {}
    for name, extra in (("NeuMF (không số đo)", ["--no-user-features"]), ("NeuMF + số đo", [])):
        ck_path = os.path.join(tmp, f"{len(models)}.pt")
        train.main(["--data", "costumehub", "--path", base + ".csv", "--full", "--save", ck_path, "--quiet",
                    "--min-interactions", "2"] + (train_args or []) + extra)
        models[name] = load_checkpoint(ck_path)
    ck0 = next(iter(models.values()))[1]
    index = {str(it): i for i, it in enumerate(ck0["item_ids"])}
    pop = np.array(ck0["item_pop"], dtype=float)

    rows = []
    for k in ks:
        res = {"Phổ biến": [], **{n: [] for n in models}}
        for u in sorted(test_users):
            hist = df[df["user"] == u].sort_values("ts").drop_duplicates("item")
            idx = [index[str(i)] for i in hist["item"] if str(i) in index]
            liked, targets = idx[:k], set(idx[k:])
            if not targets:
                continue
            p = pop.copy()
            p[liked] = -1
            res["Phổ biến"].append(_metrics(list(np.argsort(-p)[:10]), targets))
            for name, (model, ck) in models.items():
                b = body.loc[u]
                xu = user_vector(model, ck, b["height_cm"], b["weight_kg"], b.get("bust"), b.get("waist"), b.get("hip"))
                top = [i for i, _ in recommend(model, set(liked), ck["n_items"], k=10, xu=xu, seed=seed)]
                res[name].append(_metrics(top, targets))
        for name, v in res.items():
            v = np.array(v)
            rows.append({"k_chon": k, "phuong_phap": name, "so_khach": len(v),
                         "Recall@10": v[:, 0].mean(), "NDCG@10": v[:, 1].mean()})
            print(f"k={k} {name:20s} Recall@10 {v[:, 0].mean():.4f}  NDCG@10 {v[:, 1].mean():.4f}  ({len(v)} khách)",
                  flush=True)
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--eval", action="store_true", required=True)
    p.add_argument("--path", default=os.path.join(ROOT, "data", "costumehub_sim.csv"))
    p.add_argument("--out", default=os.path.join(ROOT, "runs", "costumehub", "foldin_eval.csv"))
    p.add_argument("--holdout", type=float, default=0.3)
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
