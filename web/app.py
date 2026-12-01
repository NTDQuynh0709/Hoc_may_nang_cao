"""Web demo tối giản: gợi ý trang phục + phụ kiện phối cùng cho khách mới bằng NeuMF (fold-in).

  python web/app.py            ->  http://127.0.0.1:5000

Chuẩn bị (một lần):
  python src/export_costumehub.py          # đọc sản phẩm + ảnh từ CostumeHub
  python src/simulate_customers.py         # khách mô phỏng
  python src/train.py --data costumehub --path data/costumehub_sim.csv --model neumf_f --min-interactions 2 \
      --full --epochs 10 --lr 0.005 --weight-decay 1e-5 --save runs/web.pt

Phần học máy nằm ở src/foldin.py. Web chỉ nhận lựa chọn của khách và hiển thị kết quả.
"""
import os
import sys

import numpy as np
import pandas as pd
from flask import Flask, render_template, request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from foldin import outfit, probs_for  # noqa: E402
from train import load_checkpoint  # noqa: E402

MODEL_PATH = os.environ.get("WEB_MODEL", os.path.join(ROOT, "runs", "web.pt"))
ITEMS_PATH = os.path.join(ROOT, "data", "costumehub_items.csv")
TRAIN_PATH = os.path.join(ROOT, "data", "costumehub_sim.csv")
TOP_K = 8
OUTFIT_FOR = 4          # số trang phục đầu danh sách được gợi ý phụ kiện phối cùng

app = Flask(__name__)

# ---------------------------------------------------------------- nạp mô hình và dữ liệu một lần
model, ck = load_checkpoint(MODEL_PATH)
index = {int(it): i for i, it in enumerate(ck["item_ids"])}
items = pd.read_csv(ITEMS_PATH).set_index("item")
items = items[items["status"].fillna("Còn trống") == "Còn trống"]
items = items[items.index.isin(list(index))]
MAINS = [int(i) for i in items.index if items.loc[i, "type"] != "Phụ kiện"]
ACCS = [int(i) for i in items.index if items.loc[i, "type"] == "Phụ kiện"]
pop = np.array(ck["item_pop"], dtype=float)

# đồng xuất hiện trong dữ liệu train: để giải thích "khách thích X cũng thuê Y"
_hist = pd.read_csv(TRAIN_PATH)
_users_of = _hist.groupby("item")["user"].apply(lambda s: set(map(str, s))).to_dict()

def card(pid, prob=None):
    r = items.loc[pid]
    return {"id": pid, "name": r["name"], "type": r["type"], "occasion": r["occasion"],
            "price": f"{int(r['price']):,}đ".replace(",", "."), "image": "/static/costumehub" + str(r["image"]),
            "prob": None if prob is None else round(prob * 100)}


def reason(pid, liked):
    """Giải thích bằng dữ liệu: bao nhiêu khách thích mẫu bạn chọn cũng thuê mẫu này."""
    best = max(liked, key=lambda l: len(_users_of.get(l, set()) & _users_of.get(pid, set())), default=None)
    n = len(_users_of.get(best, set()) & _users_of.get(pid, set())) if best else 0
    if n:
        return f"{n} khách đã thuê \"{items.loc[best, 'name']}\" cũng thuê mẫu này"
    return "Phù hợp với gu chung của các mẫu bạn chọn"


@app.get("/")
def index_page():
    return render_template("index.html", products=[card(p) for p in MAINS])


@app.post("/goi-y")
def recommend_page():
    liked_ids = [int(x) for x in request.form.getlist("liked") if int(x) in index]
    if not liked_ids:
        return render_template("index.html", products=[card(p) for p in MAINS],
                               error="Hãy chọn ít nhất 1 mẫu (nên chọn 3–5 mẫu).")
    liked = {index[i] for i in liked_ids}

    prob = probs_for(model, liked, ck["n_items"])
    ranked = [p for p in sorted(MAINS, key=lambda p: -prob[index[p]]) if p not in liked_ids][:TOP_K]
    results = []
    for rank, pid in enumerate(ranked):
        c = card(pid, prob[index[pid]])
        c["reason"] = reason(pid, liked_ids)
        if rank < OUTFIT_FOR and ACCS:
            acc_idx = [index[a] for a in ACCS]
            pairs = outfit(model, liked, index[pid], acc_idx, ck["n_items"], k=2)
            inv = {v: k for k, v in index.items()}
            c["outfit"] = [card(inv[i], pr) for i, pr in pairs]
        results.append(c)

    p = pop.copy()
    for l in liked:
        p[l] = -1
    popular = [card(pid) for pid in sorted(MAINS, key=lambda x: -p[index[x]])[:TOP_K]]
    return render_template("result.html", liked=[card(i) for i in liked_ids], results=results, popular=popular)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=False)
