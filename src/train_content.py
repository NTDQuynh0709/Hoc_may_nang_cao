"""Bản ĐƠN GIẢN (content-based): gợi ý trang phục bằng MỘT mạng MLP, không embedding ID, không fold-in.

Khác bản cũ (NeuMF) ở 2 điểm đã bỏ:
  - BỎ embedding theo ID khách/mẫu  -> khách = số đo, mẫu = loại/dịp/giá (đặc trưng tường minh)
  - BỎ fold-in                      -> khách mới chỉ cần nhập số đo là chấm điểm được ngay

Bài toán: phân loại nhị phân (hợp/không hợp) bằng MLP + BCE + lan truyền ngược; xếp hạng theo xác suất để gợi ý.

  python src/train_content.py --path data/costumehub_sim.csv --save runs/web_content.pt
"""
import argparse
import os
import sys
import time

import numpy as np
import torch
from torch import nn

sys.path.insert(0, os.path.dirname(__file__))
import data as D  # noqa: E402
import metrics as M  # noqa: E402
from model import ContentMLP, SideFeatures  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def build_sides(ds):
    us = SideFeatures(ds.user_feat.cat, ds.user_feat.cards, ds.user_feat.num)
    it = SideFeatures(ds.item_feat.cat, ds.item_feat.cards, ds.item_feat.num)
    return us, it


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--path", default=os.path.join(ROOT, "data", "costumehub_sim.csv"))
    p.add_argument("--save", default=os.path.join(ROOT, "runs", "web_content.pt"))
    p.add_argument("--min-interactions", type=int, default=2)
    p.add_argument("--hidden", default="32,16,8")
    p.add_argument("--epochs", type=int, default=15)
    p.add_argument("--batch-size", type=int, default=256)
    p.add_argument("--lr", type=float, default=0.005)
    p.add_argument("--weight-decay", type=float, default=1e-5)
    p.add_argument("--num-neg", type=int, default=4)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--quiet", action="store_true")
    a = p.parse_args(argv)
    say = (lambda *x, **k: None) if a.quiet else print
    torch.manual_seed(a.seed)
    rng = np.random.default_rng(a.seed)
    hidden = tuple(int(x) for x in a.hidden.split(","))

    interactions, user_meta, item_meta = D.load("costumehub", a.path)
    ds = D.prepare(interactions, a.min_interactions, 0, user_meta, item_meta, all_items=True)
    ds = D.merge_all(ds)                                   # train trên toàn bộ dữ liệu (để đưa lên web)
    if ds.user_feat is None or ds.item_feat is None:
        raise SystemExit("Content-based cần đặc trưng khách (số đo) và mẫu. Thiếu *_users.csv hoặc items.csv.")
    say(f"Dữ liệu: {ds.n_users} khách, {ds.n_items} mẫu, {len(ds.train)} tương tác train. "
        f"Đặc trưng khách {ds.user_feat.num.shape[1]} số + {len(ds.user_feat.cards)} loại; "
        f"mẫu {ds.item_feat.num.shape[1]} số + {len(ds.item_feat.cards)} loại.")

    us, it = build_sides(ds)
    model = ContentMLP(us, it, hidden)
    say(f"Mô hình ContentMLP: đầu vào {us.out_dim + it.out_dim} đặc trưng -> {hidden} -> 1 nơ-ron. "
        f"{sum(p.numel() for p in model.parameters())} tham số (KHÔNG có embedding ID).")

    opt = torch.optim.Adam(model.parameters(), lr=a.lr, weight_decay=a.weight_decay)
    loss_fn = nn.BCEWithLogitsLoss()
    for epoch in range(1, a.epochs + 1):
        model.train()
        u, i, y = D.training_samples(ds, a.num_neg, rng)
        perm = rng.permutation(len(y))
        u, i, y = (torch.as_tensor(arr[perm]) for arr in (u, i, y))
        total = 0.0
        for s in range(0, len(y), a.batch_size):
            sl = slice(s, s + a.batch_size)
            loss = loss_fn(model(u[sl], i[sl]), y[sl])
            opt.zero_grad(); loss.backward(); opt.step()
            total += loss.item() * len(y[sl])
        say(f"epoch {epoch:2d}  train_loss {total / len(y):.4f}")

    os.makedirs(os.path.dirname(os.path.abspath(a.save)), exist_ok=True)
    torch.save({
        "state": model.state_dict(), "hidden": hidden,
        "n_items": ds.n_items, "item_ids": ds.item_ids,
        "feat_spec": {"user": SideFeatures.spec(ds.user_feat), "item": SideFeatures.spec(ds.item_feat)},
        "item_pop": ds.item_pop.tolist(),
    }, a.save)
    say("Đã lưu", a.save)
    return model, ds


def load_content(path, device="cpu"):
    ck = torch.load(path, map_location=device, weights_only=False)
    us = SideFeatures.from_spec(ck["feat_spec"]["user"])
    it = SideFeatures.from_spec(ck["feat_spec"]["item"])
    model = ContentMLP(us, it, tuple(ck["hidden"]))
    model.load_state_dict(ck["state"]); model.eval()
    return model, ck


def user_features(model, ck, height_cm=None, weight_kg=None, bust=None, waist=None, hip=None):
    """Vector đặc trưng khách mới từ số đo (KHÔNG fold-in): body_profile -> encode_raw -> SideFeatures.vector."""
    enc = ck["feat_spec"]["user"]["encoder"]
    codes, nums = D.encode_raw(enc, D.body_profile(height_cm, weight_kg, bust, waist, hip))
    with torch.no_grad():
        return model.user_side.vector(codes, nums)


def scores_for(model, ck, xu):
    """Xác suất hợp của khách (xu) với MỌI mẫu — một lần feedforward, không vòng lặp tối ưu."""
    with torch.no_grad():
        return torch.sigmoid(model.score_new_user(xu, torch.arange(ck["n_items"]))).numpy()


if __name__ == "__main__":
    main()
