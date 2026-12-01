"""Web demo: gợi ý trang phục + phụ kiện phối cùng cho khách mới bằng NeuMF + số đo (fold-in).

  python web/app.py            ->  http://127.0.0.1:5000

Chuẩn bị (một lần):
  python src/export_costumehub.py          # đọc sản phẩm + ảnh từ CostumeHub
  python src/simulate_customers.py         # khách mô phỏng (có số đo)
  python src/train.py --data costumehub --path data/costumehub_sim.csv --model neumf_f --min-interactions 2 \
      --full --epochs 10 --lr 0.005 --weight-decay 1e-5 --save runs/web.pt

Phần học máy nằm ở src/foldin.py và src/model.py. Web chỉ nhận thông tin khách và hiển thị kết quả.
"""
import os
import re
import sys

import numpy as np
import pandas as pd
from flask import Flask, jsonify, render_template, request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from data import body_profile  # noqa: E402
from foldin import outfit, probs_for, user_vector  # noqa: E402
from train import load_checkpoint  # noqa: E402

MODEL_PATH = os.environ.get("WEB_MODEL", os.path.join(ROOT, "runs", "web.pt"))
ITEMS_PATH = os.path.join(ROOT, "data", "costumehub_items.csv")
TRAIN_PATH = os.path.join(ROOT, "data", "costumehub_sim.csv")
TOP_K, OUTFIT_FOR = 8, 4
OCCASIONS = {                                   # nhãn hiển thị -> biểu thức khớp trường Occasion
    "Đám cưới, ăn hỏi": r"cưới|ăn hỏi", "Kỷ yếu, tốt nghiệp": r"kỷ yếu|tốt nghiệp", "Tết, lễ hội": r"tết|lễ hội",
    "Dạ tiệc, sự kiện": r"dạ tiệc|sự kiện", "Chụp ảnh, du lịch": r"chụp ảnh|du lịch",
}

app = Flask(__name__)

# ---------------------------------------------------------------- nạp mô hình và dữ liệu một lần
model, ck = load_checkpoint(MODEL_PATH)
index = {int(it): i for i, it in enumerate(ck["item_ids"])}
inv = {v: k for k, v in index.items()}
items = pd.read_csv(ITEMS_PATH).set_index("item")
items = items[(items["status"].fillna("Còn trống") == "Còn trống") & items.index.isin(list(index))]
MAINS = [int(i) for i in items.index if items.loc[i, "type"] != "Phụ kiện"]
ACCS = [index[int(i)] for i in items.index if items.loc[i, "type"] == "Phụ kiện"]
pop = np.array(ck["item_pop"], dtype=float)
_hist = pd.read_csv(TRAIN_PATH)
_users_of = _hist.groupby("item")["user"].apply(lambda s: set(map(str, s))).to_dict()


def occ_tags(pid):
    occ = str(items.loc[pid, "occasion"])
    return [k for k, pat in OCCASIONS.items() if re.search(pat, occ, re.I)]


def card(pid, prob=None):
    r = items.loc[pid]
    return {"id": pid, "name": r["name"], "type": r["type"], "occ": occ_tags(pid),
            "price": f"{int(r['price']):,}đ".replace(",", "."), "image": "/static/costumehub" + str(r["image"]),
            "prob": None if prob is None else round(prob * 100)}


def reason(pid, liked):
    best = max(liked, key=lambda l: len(_users_of.get(l, set()) & _users_of.get(pid, set())), default=None)
    n = len(_users_of.get(best, set()) & _users_of.get(pid, set())) if best else 0
    if n:
        return f"{n} khách thích \"{items.loc[best, 'name']}\" cũng thuê mẫu này"
    return "Hợp với dáng người và gu chung của khách giống bạn"


def profile_labels(p):
    out = [p[k] for k in ("voc_dang", "the_trang") if isinstance(p[k], str)]
    if isinstance(p["dang_3_vong"], str):
        out.append("dáng " + p["dang_3_vong"])
    return out


def num(name):
    try:
        return float(request.values.get(name) or 0) or None
    except ValueError:
        return None


@app.get("/")
def index_page():
    return render_template("index.html", products=[card(p) for p in MAINS], occasions=list(OCCASIONS))


@app.get("/api/dang-nguoi")
def api_body():
    p = body_profile(num("h"), num("w"), num("b"), num("wa"), num("hp"))
    bmi = None if np.isnan(p["bmi"]) else round(p["bmi"], 1)
    return jsonify(labels=profile_labels(p), bmi=bmi)


@app.post("/goi-y")
def recommend_page():
    h, w, b, wa, hp = num("height"), num("weight"), num("bust"), num("waist"), num("hip")
    occ = [o for o in request.form.getlist("dip") if o in OCCASIONS]
    liked_ids = [int(x) for x in request.form.getlist("liked") if int(x) in index][:5]
    liked = {index[i] for i in liked_ids}
    xu = user_vector(model, ck, h, w, b, wa, hp)

    prob = probs_for(model, liked, ck["n_items"], xu=xu)
    cands = [p for p in MAINS if p not in liked_ids and (not occ or set(occ_tags(p)) & set(occ))] or MAINS
    ranked = sorted(cands, key=lambda p: -prob[index[p]])[:TOP_K]
    results = []
    for rank, pid in enumerate(ranked):
        c = card(pid, prob[index[pid]])
        c["reason"] = reason(pid, liked_ids)
        if rank < OUTFIT_FOR and ACCS:
            c["outfit"] = [card(inv[i], pr) for i, pr in outfit(model, liked, index[pid], ACCS, ck["n_items"], k=2, xu=xu)]
        results.append(c)
    popular = [card(p) for p in sorted(cands, key=lambda p: -pop[index[p]])[:TOP_K]]

    prof = body_profile(h, w, b, wa, hp)
    return render_template("result.html", name=request.form.get("name", "").strip(), labels=profile_labels(prof),
                           occ=occ, liked=[card(i) for i in liked_ids], results=results, popular=popular)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=False)
