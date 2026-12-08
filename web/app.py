"""Web demo: khách nhập số đo (+ sở thích) -> mạng MLP chấm điểm mọi trang phục -> gợi ý kèm size phù hợp.

  python web/app.py            ->  http://127.0.0.1:5000

Chuẩn bị (một lần):
  python src/simulate_customers.py     # khách mô phỏng có số đo
  python src/train.py                  # huấn luyện MLP -> runs/web_content.pt

Phần học máy nằm ở src/model.py và src/train.py. Web chỉ nhận thông tin khách, gọi mô hình và hiển thị.
"""
import json
import os
import re
import sys

import numpy as np
import pandas as pd
from flask import Flask, jsonify, render_template, request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
import data as D  # noqa: E402
from model import load_model  # noqa: E402
from train import score_items  # noqa: E402

MODEL_PATH = os.environ.get("WEB_MODEL", os.path.join(ROOT, "runs", "web_content.pt"))
TOP_K = 9
TYPES = ["Áo dài", "Váy tiệc"]                  # loại trang phục chính
COLORS = {                                      # màu hiển thị -> (từ khóa trong tên sản phẩm, mã màu chấm tròn)
    "Đỏ": (r"đỏ", "#c0392b"), "Hồng": (r"hồng", "#e8a0b4"), "Tím": (r"tím", "#7d4e9e"),
    "Trắng": (r"trắng|ngà", "#f4f1ea"), "Cam": (r"cam", "#e07b39"), "Xanh": (r"xanh|navy", "#3f7f9a"),
}
# ô số đo: (tên, nhãn, ví dụ, nhỏ nhất, lớn nhất) - dùng chung cho kiểm tra ở trình duyệt và máy chủ
FIELDS = [("height", "Chiều cao (cm)", 158, 130, 200), ("weight", "Cân nặng (kg)", 50, 30, 150),
          ("bust", "Vòng 1 – ngực (cm)", 84, 60, 150), ("waist", "Vòng 2 – eo (cm)", 66, 45, 130),
          ("hip", "Vòng 3 – hông (cm)", 90, 60, 160)]
REQUIRED = ("height", "weight")                 # bắt buộc để tư vấn; 3 vòng không bắt buộc
NAME_RE = re.compile(r"[^\W\d_]+(?: [^\W\d_]+)*")   # chỉ chữ cái (có dấu) và khoảng trắng

app = Flask(__name__)

# ---------------------------------------------------------------- nạp mô hình và sản phẩm một lần
if not os.path.exists(MODEL_PATH):
    sys.exit(f"Không tìm thấy mô hình {MODEL_PATH}.\nBản nộp đã có sẵn runs/web_content.pt; nếu lỡ xóa, chạy lại: python src/train.py")
model, ck = load_model(MODEL_PATH)
items = D.load_items()                                  # 80 sản phẩm còn cho thuê, đúng thứ tự lúc train
item_X, _, _ = D.item_matrix(items, ck["price_mean"], ck["price_std"])
pop = np.array(ck["item_pop"])
MAINS = [k for k in range(len(items)) if items.loc[k, "type"] != "Phụ kiện"]   # web chỉ hiển thị trang phục, không có phụ kiện
SIZE_KEYS = {"height": "Chiều cao", "bust": "Vòng 1", "waist": "Vòng 2", "hip": "Vòng 3"}


def occ_tags(k):
    return D.occasion_tags(items.loc[k, "occasion"])


def color_tags(k):
    return [c for c, (pat, _) in COLORS.items() if re.search(pat, str(items.loc[k, "name"]), re.I)]


def size_chart(k):
    """Bảng size của mẫu, ví dụ {"S": {"height": "150-158", "bust": "80-84", ...}, "M": {...}}."""
    try:
        return json.loads(items.loc[k, "size_chart"])
    except (TypeError, ValueError):
        return {}


def suggest_size(k, meas):
    """Size gợi ý (QUY TẮC, không phải mô hình học máy): với mỗi size, cộng số cm mà số đo của khách
    nằm NGOÀI khoảng của size đó (chiều cao, vòng 1, 2, 3 - số nào khách có nhập); chọn size lệch ít nhất.
    Trả về None nếu mẫu không có bảng size hoặc khách chưa nhập số đo nào dùng được."""
    chart, used = size_chart(k), {key: v for key, v in meas.items() if v is not None and key in SIZE_KEYS}
    if not chart or not used:
        return None
    best, best_gap = None, None
    for size, ranges in chart.items():
        gap = 0.0
        for key, v in used.items():
            if key in ranges:
                lo, hi = (float(x) for x in str(ranges[key]).split("-"))
                gap += max(0.0, lo - v, v - hi)
        if best_gap is None or gap < best_gap:
            best, best_gap = size, gap
    note = ("vừa với mọi số đo bạn nhập" if best_gap == 0 else
            f"gần nhất, lệch khoảng {best_gap:g} cm so với bảng size" if best_gap <= 10 else
            f"lệch {best_gap:g} cm so với bảng size, nên hỏi cửa hàng để chỉnh / may đo")
    return {"size": best, "note": note, "used": [SIZE_KEYS[key] for key in used]}


def card(k, prob=None, meas=None):
    r = items.loc[k]
    return {"id": int(k), "name": r["name"], "type": r["type"], "occ": occ_tags(k), "colors": color_tags(k),
            "occasion": str(r["occasion"]), "status": str(r.get("status") or "Còn trống"),
            "price": f"{int(r['price']):,}đ".replace(",", "."), "price_v": int(r["price"]),
            "image": "/static/costumehub" + str(r["image"]), "prob": None if prob is None else round(float(prob) * 100),
            "chart": size_chart(k), "size": suggest_size(k, meas) if meas else None}


def read_measurements():
    """Số đo hợp lệ khách nhập (None nếu để trống / sai)."""
    return {key: num(key) for key in ("height", "weight", "bust", "waist", "hip")}


def customer_scores(meas):
    """Số đo -> dáng người -> vector 17 số -> mạng MLP -> xác suất hợp với từng trang phục."""
    profile = D.body_profile(*(meas[k] for k in ("height", "weight", "bust", "waist", "hip")))
    return profile, score_items(model, D.user_vector(profile, ck["scaler"]), item_X)


def profile_labels(p):
    out = [p[k] for k in ("voc_dang", "the_trang") if p[k]]
    return out + (["dáng " + p["dang_3_vong"]] if p["dang_3_vong"] else [])


def num(name):
    """Số đo hợp lệ trong giới hạn, ngược lại None."""
    lim = {k: (lo, hi) for k, _, _, lo, hi in FIELDS}
    try:
        v = float((request.values.get(name) or "nan").replace(",", "."))
    except ValueError:
        return None
    lo, hi = lim.get(name, (0, float("inf")))
    return v if lo <= v <= hi else None


def validate(form):
    """Trả về {tên ô: thông báo lỗi}; rỗng nghĩa là hợp lệ."""
    errors = {}
    for key, label, _, lo, hi in FIELDS:
        short = label.split(" (")[0]
        raw = form.get(key, "").strip().replace(",", ".")
        if not raw:
            if key in REQUIRED:
                errors[key] = f"Vui lòng nhập {short.lower()} để được tư vấn phù hợp."
            continue
        try:
            v = float(raw)
        except ValueError:
            errors[key] = f"{short} phải là số, không chứa chữ."
            continue
        if not lo <= v <= hi:
            errors[key] = f"{short} phải từ {lo} đến {hi} {label.split('(')[-1].rstrip(')')}."
    name = " ".join(form.get("name", "").split())
    if any(c.isdigit() for c in name):
        errors["name"] = "Tên không được chứa chữ số."
    elif name and not NAME_RE.fullmatch(name):
        errors["name"] = "Tên chỉ gồm chữ cái và khoảng trắng, không có ký tự đặc biệt."
    elif len(name) > 40:
        errors["name"] = "Tên tối đa 40 ký tự."
    return errors


def candidates(prefs):
    """Mẫu chính khớp dịp + loại + màu khách chọn. Không còn mẫu nào thì nới dần: bỏ màu, rồi loại, rồi dịp."""
    def ok(k, keys):
        have = {"dip": occ_tags(k), "loai": [items.loc[k, "type"]], "mau": color_tags(k)}
        return all(not prefs[key] or set(prefs[key]) & set(have[key]) for key in keys)
    names = {"mau": "màu", "loai": "loại trang phục", "dip": "dịp mặc"}
    for keys, dropped in ((("dip", "loai", "mau"), []), (("dip", "loai"), ["mau"]), (("dip",), ["mau", "loai"]),
                          ((), ["mau", "loai", "dip"])):
        c = [k for k in MAINS if ok(k, keys)]
        if c:
            dropped = [names[d] for d in dropped if prefs[d]]
            return c, (f"Không có mẫu khớp đủ mọi lựa chọn, đã bỏ bớt điều kiện {', '.join(dropped)}." if dropped else "")
    return MAINS, ""


@app.get("/")
def index_page():
    return render_template("index.html", occasions=list(D.OCCASIONS), fields=FIELDS, required=REQUIRED,
                           types=TYPES, colors=COLORS)


@app.get("/api/dang-nguoi")
def api_body():
    """Dáng người suy ra từ số đo (hiển thị ngay khi khách nhập)."""
    p = D.body_profile(*(num(k) for k in ("height", "weight", "bust", "waist", "hip")))
    return jsonify(labels=profile_labels(p), bmi=None if p["bmi"] != p["bmi"] else round(p["bmi"], 1))


@app.post("/api/goi-y")
def api_recommend():
    errors = validate(request.form)
    if errors:
        return jsonify(errors=errors), 400
    # 1-2. số đo -> mạng MLP -> xác suất hợp với từng trang phục
    meas = read_measurements()
    profile, prob = customer_scores(meas)
    # 3. lọc theo sở thích, xếp theo xác suất, kèm size gợi ý
    prefs = {"dip": [o for o in request.form.getlist("dip") if o in D.OCCASIONS],
             "loai": [t for t in request.form.getlist("loai") if t in TYPES],
             "mau": [c for c in request.form.getlist("mau") if c in COLORS]}
    cands, relaxed = candidates(prefs)
    results = [card(k, prob[k], meas) for k in sorted(cands, key=lambda k: -prob[k])[:TOP_K]]
    popular = [card(k, prob[k], meas) for k in sorted(cands, key=lambda k: -pop[k])[:TOP_K]]
    return jsonify(name=" ".join(request.form.get("name", "").split()), labels=profile_labels(profile),
                   bmi=None if profile["bmi"] != profile["bmi"] else round(profile["bmi"], 1),
                   occ=prefs["dip"], loai=prefs["loai"], mau=prefs["mau"], relaxed=relaxed,
                   has_rounds=all(num(k) for k in ("bust", "waist", "hip")), results=results, popular=popular)


@app.post("/api/trang-phuc")
def api_catalog():
    """Danh sách toàn bộ trang phục. Nếu khách đã nhập số đo hợp lệ thì kèm điểm MLP và size gợi ý."""
    if validate(request.form):
        return jsonify(items=[card(k) for k in MAINS], scored=False)
    meas = read_measurements()
    _, prob = customer_scores(meas)
    return jsonify(items=[card(k, prob[k], meas) for k in MAINS], scored=True)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=False)
