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
TOP_K = 9
OCCASIONS = {                                   # nhãn hiển thị -> biểu thức khớp trường Occasion
    "Đám cưới, ăn hỏi": r"cưới|ăn hỏi", "Kỷ yếu, tốt nghiệp": r"kỷ yếu|tốt nghiệp", "Tết, lễ hội": r"tết|lễ hội",
    "Dạ tiệc, sự kiện": r"dạ tiệc|sự kiện", "Chụp ảnh, du lịch": r"chụp ảnh|du lịch",
}
TYPES = ["Áo dài", "Váy tiệc"]                  # loại trang phục chính
COLORS = {                                      # màu hiển thị -> (từ khóa trong tên sản phẩm, mã màu chấm tròn)
    "Đỏ": (r"đỏ", "#c0392b"), "Hồng": (r"hồng", "#e8a0b4"), "Tím": (r"tím", "#7d4e9e"),
    "Trắng": (r"trắng|ngà", "#f4f1ea"), "Cam": (r"cam", "#e07b39"), "Xanh": (r"xanh|navy", "#3f7f9a"),
}

# ô số đo: (tên, nhãn, ví dụ, nhỏ nhất, lớn nhất) — dùng chung cho kiểm tra ở trình duyệt và máy chủ
FIELDS = [("height", "Chiều cao (cm)", 158, 130, 200), ("weight", "Cân nặng (kg)", 50, 30, 150),
          ("bust", "Vòng 1 – ngực (cm)", 84, 60, 150), ("waist", "Vòng 2 – eo (cm)", 66, 45, 130),
          ("hip", "Vòng 3 – hông (cm)", 90, 60, 160)]
REQUIRED = ("height", "weight")                 # bắt buộc để tư vấn; 3 vòng không bắt buộc
NAME_RE = re.compile(r"[^\W\d_]+(?: [^\W\d_]+)*")   # chỉ chữ cái (có dấu) và khoảng trắng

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
probs_for(model, set(), ck["n_items"], xu=user_vector(model, ck))   # chạy thử một lần để lần gợi ý đầu không bị chậm


def occ_tags(pid):
    occ = str(items.loc[pid, "occasion"])
    return [k for k, pat in OCCASIONS.items() if re.search(pat, occ, re.I)]


def color_tags(pid):
    return [k for k, (pat, _) in COLORS.items() if re.search(pat, str(items.loc[pid, "name"]), re.I)]


def card(pid, prob=None):
    r = items.loc[pid]
    return {"id": pid, "name": r["name"], "type": r["type"], "occ": occ_tags(pid), "colors": color_tags(pid),
            "price": f"{int(r['price']):,}đ".replace(",", "."), "price_v": int(r["price"]), "image": "/static/costumehub" + str(r["image"]),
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
    """Số đo hợp lệ trong giới hạn, ngược lại None (dùng cho xem trước dáng người)."""
    lim = {k: (lo, hi) for k, _, _, lo, hi in FIELDS}
    key = {"h": "height", "w": "weight", "b": "bust", "wa": "waist", "hp": "hip"}.get(name, name)
    try:
        v = float((request.values.get(name) or "nan").replace(",", "."))
    except ValueError:
        return None
    lo, hi = lim.get(key, (0, float("inf")))
    return v if lo <= v <= hi else None


def validate(form, required=()):
    """Trả về {tên ô: thông báo lỗi}; rỗng nghĩa là hợp lệ."""
    errors = {}
    for key, label, _, _, _ in FIELDS:
        if key in required and not form.get(key, "").strip():
            errors[key] = f"Vui lòng nhập {label.split(' (')[0].lower()} để được tư vấn phù hợp."
    name = " ".join(form.get("name", "").split())
    if any(c.isdigit() for c in name):
        errors["name"] = "Tên không được chứa chữ số."
    elif name and not NAME_RE.fullmatch(name):
        errors["name"] = "Tên chỉ gồm chữ cái và khoảng trắng, không có ký tự đặc biệt."
    elif len(name) > 40:
        errors["name"] = "Tên tối đa 40 ký tự."
    for key, label, _, lo, hi in FIELDS:
        raw = form.get(key, "").strip().replace(",", ".")
        if not raw or key in errors:
            continue
        try:
            v = float(raw)
        except ValueError:
            errors[key] = f"{label.split(' (')[0]} phải là số, không chứa chữ."
            continue
        if not lo <= v <= hi:
            errors[key] = f"{label.split(' (')[0]} phải từ {lo} đến {hi} {label.split('(')[-1].rstrip(')')}."
    return errors


@app.get("/")
def index_page():
    return render_template("index.html", products=[card(p) for p in MAINS], occasions=list(OCCASIONS), fields=FIELDS,
                           required=REQUIRED, types=TYPES, colors=COLORS)


@app.get("/api/dang-nguoi")
def api_body():
    """Dáng người suy ra từ số đo (hiển thị ngay khi khách nhập)."""
    p = body_profile(*(num(k) for k in ("height", "weight", "bust", "waist", "hip")))
    bmi = None if np.isnan(p["bmi"]) else round(p["bmi"], 1)
    return jsonify(labels=profile_labels(p), bmi=bmi)


def read_customer():
    """Đọc thông tin khách từ form: (vector số đo, mẫu đã thích, dịp, nhãn dáng người)."""
    h, w, b, wa, hp = (num(k) for k in ("height", "weight", "bust", "waist", "hip"))
    liked_ids = [int(x) for x in request.form.getlist("liked") if x.isdigit() and int(x) in index][:5]
    prefs = {"dip": [o for o in request.form.getlist("dip") if o in OCCASIONS],
             "loai": [t for t in request.form.getlist("loai") if t in TYPES],
             "mau": [c for c in request.form.getlist("mau") if c in COLORS]}
    return user_vector(model, ck, h, w, b, wa, hp), liked_ids, prefs, body_profile(h, w, b, wa, hp)


def candidates(prefs, exclude):
    """Mẫu thỏa dịp + loại + màu khách chọn. Không còn mẫu nào thì nới dần: bỏ màu, rồi loại, rồi dịp."""
    def ok(p, keys):
        return all(not prefs[k] or set(prefs[k]) & set(
            {"dip": occ_tags(p), "loai": [items.loc[p, "type"]], "mau": color_tags(p)}[k]) for k in keys)
    names = {"mau": "màu", "loai": "loại trang phục", "dip": "dịp mặc"}
    for keys, dropped in ((("dip", "loai", "mau"), []), (("dip", "loai"), ["mau"]), (("dip",), ["mau", "loai"]), ((), ["mau", "loai", "dip"])):
        c = [p for p in MAINS if p not in exclude and ok(p, keys)]
        if c:
            dropped = [names[k] for k in dropped if prefs[k]]
            return c, (f"Không có mẫu khớp đủ mọi lựa chọn, đã bỏ bớt điều kiện {', '.join(dropped)}." if dropped else "")
    return MAINS, ""


def outfit_set(pid, liked_ids, xu):
    """Bộ phối cho mẫu pid: fold-in lại với pid như đã chọn, xếp hạng riêng nhóm phụ kiện."""
    liked = {index[i] for i in liked_ids}
    return [card(inv[i], pr) for i, pr in outfit(model, liked, index[pid], ACCS, ck["n_items"], k=2, xu=xu)] if ACCS else []


@app.post("/api/goi-y")
def api_recommend():
    errors = validate(request.form, REQUIRED)
    if errors:
        return jsonify(errors=errors), 400
    xu, liked_ids, prefs, prof = read_customer()
    prob = probs_for(model, {index[i] for i in liked_ids}, ck["n_items"], xu=xu)
    cands, relaxed = candidates(prefs, set(liked_ids))
    results = []
    for pid in sorted(cands, key=lambda p: -prob[index[p]])[:TOP_K]:
        c = card(pid, prob[index[pid]])
        c["reason"] = reason(pid, liked_ids)
        results.append(c)
    results[0]["outfit"] = outfit_set(results[0]["id"], liked_ids, xu)      # set phối cho mẫu phù hợp nhất
    popular = [card(p) for p in sorted(cands, key=lambda p: -pop[index[p]])[:TOP_K]]
    bmi = None if np.isnan(prof["bmi"]) else round(prof["bmi"], 1)
    return jsonify(name=" ".join(request.form.get("name", "").split()), labels=profile_labels(prof), bmi=bmi,
                   occ=prefs["dip"], loai=prefs["loai"], mau=prefs["mau"], relaxed=relaxed,
                   has_rounds=all(num(k) for k in ("bust", "waist", "hip")),
                   n_liked=len(liked_ids), results=results, popular=popular)


@app.post("/api/phoi")
def api_outfit():
    """Set phối cho một mẫu khác khi khách bấm chọn nó."""
    if validate(request.form, REQUIRED):
        return jsonify(outfit=[]), 400
    xu, liked_ids, _, _ = read_customer()
    pid = int(request.form.get("item", "0") or 0)
    return jsonify(outfit=outfit_set(pid, liked_ids, xu) if pid in MAINS else [])


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=False)
