"""Sinh top-K gợi ý cho mỗi khách từ checkpoint, bỏ các mẫu khách đã tương tác.

  python src/recommend.py --ckpt runs/neumf_costumehub.pt --k 10 --out runs/recommendations.csv \
      --json ../CostumeHub-demo-main/CostumeHub-demo-main/ml/recommendations.json

CSV ra: user,item,rank,score (mã gốc của CostumeHub: UserID, ProductID).
JSON (--json) cho web: {"users": {"<UserID>": [ProductID, ...]}, "popular": [...]}.
Khách chưa có trong mô hình thì web dùng danh sách "popular".
"""
import argparse
import csv
import json
import os
import sys
from datetime import datetime, timezone

import numpy as np
import torch

sys.path.insert(0, os.path.dirname(__file__))
from train import load_checkpoint  # noqa: E402


@torch.no_grad()
def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--ckpt", required=True)
    p.add_argument("--k", type=int, default=10)
    p.add_argument("--out", default="runs/recommendations.csv")
    p.add_argument("--json", help="ghi thêm file JSON cho web CostumeHub đọc (RECS_FILE)")
    a = p.parse_args()

    model, ck = load_checkpoint(a.ckpt)
    model.eval()
    n_items = ck["n_items"]
    items = torch.arange(n_items)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    by_user = {}

    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["user", "item", "rank", "score"])
        for u in range(ck["n_users"]):
            scores = torch.sigmoid(model(torch.full((n_items,), u), items)).numpy()
            scores[list(ck["seen"][u])] = -np.inf
            top = [i for i in np.argsort(-scores)[: a.k] if np.isfinite(scores[i])]
            by_user[ck["user_ids"][u]] = [ck["item_ids"][i] for i in top]
            for r, i in enumerate(top, 1):
                w.writerow([ck["user_ids"][u], ck["item_ids"][i], r, f"{scores[i]:.6f}"])

    pop_path = os.path.splitext(a.out)[0] + "_popular.csv"
    pop = np.array(ck["item_pop"])
    popular = [ck["item_ids"][i] for i in np.argsort(-pop)[: a.k]]
    with open(pop_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["item", "rank", "count"])
        for r, i in enumerate(np.argsort(-pop)[: a.k], 1):
            w.writerow([ck["item_ids"][i], r, int(pop[i])])
    print("Đã ghi", a.out, "và", pop_path)

    if a.json:
        os.makedirs(os.path.dirname(os.path.abspath(a.json)), exist_ok=True)
        payload = {
            "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "model": ck["args"]["model"],
            "test": ck.get("test"),
            "users": {str(k): v for k, v in by_user.items()},
            "popular": popular,
        }
        tmp = a.json + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, default=_plain)
        os.replace(tmp, a.json)   # web không bao giờ đọc phải file ghi dở
        print("Đã ghi", a.json, f"({len(by_user)} khách)")


def _plain(x):
    return x.item() if hasattr(x, "item") else str(x)


if __name__ == "__main__":
    main()
