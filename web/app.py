"""Web demo: khách nhập số đo (+ dịp mặc, loại) -> mạng MLP chấm điểm mọi trang phục -> gợi ý kèm size phù hợp.

  python web/app.py            ->  http://127.0.0.1:5000

Mô hình đã train có sẵn ở runs/web_content.pt (train lại: python src/train.py).

Phần học máy nằm ở src/model.py và src/train.py. Web chỉ nhận thông tin khách, gọi mô hình và hiển thị.
"""
import json
import os
import sys

import numpy as np
import pandas as pd
from flask import Flask, jsonify, render_template, request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
import data as D  # noqa: E402
from model import load_model  # noqa: E402
from train import rank_items, score_items  # noqa: E402

MODEL_PATH = os.environ.get("WEB_MODEL", os.path.join(ROOT, "runs", "web_content.pt"))
TOP_K = 9
TYPES = ["Áo dài truyền thống", "Áo dài cách tân", "Áo dài cưới hỏi", "Váy tiệc", "Đầm dạ hội", "Váy maxi, đi biển"]  # bộ lọc loại
# ô số đo: (tên, nhãn, ví dụ, nhỏ nhất, lớn nhất) - dùng chung cho kiểm tra ở trình duyệt và máy chủ
FIELDS = [("height", "Chiều cao (cm)", 158, 130, 200), ("weight", "Cân nặng (kg)", 50, 30, 150),
          ("bust", "Vòng 1 – ngực (cm)", 84, 60, 150), ("waist", "Vòng 2 – eo (cm)", 66, 45, 130),
          ("hip", "Vòng 3 – hông (cm)", 90, 60, 160)]
REQUIRED = ("height", "weight")                 # bắt buộc để tư vấn; 3 vòng không bắt buộc

app = Flask(__name__)

# ---------------------------------------------------------------- nạp mô hình và sản phẩm một lần
if not os.path.exists(MODEL_PATH):
    sys.exit(f"Không tìm thấy mô hình {MODEL_PATH}.\nBản nộp đã có sẵn runs/web_content.pt; nếu lỡ xóa, chạy lại: python src/train.py")
model, ck = load_model(MODEL_PATH)
items = D.load_items()                                  # 66 trang phục, đúng thứ tự lúc train
item_X = D.item_matrix(items)                           # 10 số kiểu dáng của mỗi trang phục
pop = np.array(ck["item_pop"])                          # số lượt thuê mỗi mẫu trong tập train
ALL = list(range(len(items)))
SIZE_KEYS = {"height": "Chiều cao", "bust": "Vòng 1", "waist": "Vòng 2", "hip": "Vòng 3"}


def occ_tags(k):
    return D.occasion_tags(items.loc[k, "occasion"])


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
    return {"id": int(k), "name": r["name"], "type": r["style"],
            "shape": [str(r[col]) for col, _, _ in D.ITEM_ATTRS],            # kiểu dáng: phom, độ dài, vai, chất liệu
            "occ": occ_tags(k),
            "occasion": str(r["occasion"]), "status": str(r.get("status") or "Còn trống"),
            "image": "/static/costumehub" + str(r["image"]), "prob": None if prob is None else round(float(prob) * 100),
            "rents": int(pop[k]),                                       # số lượt thuê trong tập train
            "chart": size_chart(k), "size": suggest_size(k, meas) if meas else None,
            "x": [int(v) for v in item_X[k]]}                       # 10 số kiểu dáng đưa vào MLP


def read_measurements():
    """Số đo hợp lệ khách nhập (None nếu để trống / sai)."""
    return {key: num(key) for key in ("height", "weight", "bust", "waist", "hip")}


def customer_scores(meas):
    """Số đo -> dáng người -> vector 17 số -> mạng MLP -> điểm phù hợp (0..1) với từng trang phục."""
    profile = D.body_profile(*(meas[k] for k in ("height", "weight", "bust", "waist", "hip")))
    return profile, score_items(model, D.user_vector(profile, ck["scaler"]), item_X)


def profile_labels(p):
    out = [p[k] for k in ("voc_dang", "the_trang") if p[k]]
    return out + (["dáng " + p["dang_3_vong"]] if p["dang_3_vong"] else [])


NUM_NAMES = {"height_cm": ("Chiều cao", "cm"), "weight_kg": ("Cân nặng", "kg"), "bust": ("Vòng 1", "cm"),
             "waist": ("Vòng 2", "cm"), "hip": ("Vòng 3", "cm"), "bmi": ("BMI", "")}
CAT_NAMES = {"voc_dang": "Vóc dáng", "the_trang": "Thể trạng", "dang_3_vong": "Dáng 3 vòng"}


def model_input(profile):
    """Khung "Mô hình thấy gì": 17 số của khách đúng như đưa vào MLP, kèm cách tính từng số."""
    vec = D.user_vector(profile, ck["scaler"])
    nums = []
    for i, c in enumerate(D.USER_NUM):
        mean, std = ck["scaler"][c]
        raw = profile[c]
        nums.append({"name": NUM_NAMES[c][0], "unit": NUM_NAMES[c][1], "raw": None if raw != raw else round(float(raw), 1),
                     "mean": round(mean, 2), "std": round(std, 2), "z": round(float(vec[i]), 2)})
    cats = [{"name": CAT_NAMES[c], "options": values, "value": profile[c],
             "vec": [1 if profile[c] == v else 0 for v in values]} for c, values in D.USER_CAT.items()]
    return {"nums": nums, "cats": cats, "vector": [round(float(v), 2) for v in vec],
            "n_user": D.N_USER_FEATURES, "n_item": D.N_ITEM_FEATURES, "n_in": ck["n_in"],
            "item_attrs": [{"name": name, "values": values} for _, name, values in D.ITEM_ATTRS],
            "hidden": list(ck["hidden"]), "n_params": ck["n_params"]}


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
    return errors


def candidates(dip, loai):
    """LỌC theo nhu cầu (không phải học máy): mẫu hợp một trong các dịp và thuộc một trong các loại khách chọn
    (không chọn = không lọc). Không còn mẫu nào thì bỏ điều kiện loại."""
    def ok(k, use_loai=True):
        return ((not dip or set(dip) & set(occ_tags(k))) and
                (not use_loai or not loai or items.loc[k, "style"] in loai))
    c = [k for k in ALL if ok(k)]
    if c:
        return c, ""
    return [k for k in ALL if ok(k, False)], "Không có mẫu khớp cả dịp mặc và loại đã chọn, đang hiện mọi loại hợp dịp."


@app.get("/")
def index_page():
    return render_template("index.html", occasions=list(D.OCCASIONS), fields=FIELDS, required=REQUIRED, types=TYPES)


def vn(x):
    """Số kiểu Việt Nam, không dùng dạng 1e-05: 0.005 -> '0,005', 1e-5 -> '0,00001'."""
    return f"{x:.10f}".rstrip("0").rstrip(".").replace(".", ",")


def experiments():
    """Bảng thí nghiệm so sánh (runs/experiments_summary.csv do src/experiments.py tạo), nếu đã chạy."""
    path = os.path.join(ROOT, "runs", "experiments_summary.csv")
    if not os.path.exists(path):
        return []
    df = pd.read_csv(path)
    return [{"model": r["model"], "val_loss": None if pd.isna(r["val_loss"]) else float(r["val_loss"]),
             "recall": r["recall"], "recall_std": r["recall_std"], "ndcg": r["ndcg"], "ndcg_std": r["ndcg_std"],
             "chosen": bool(r["chosen"])} for _, r in df.iterrows()]


def model_info():
    """Tab "Mô hình học máy": mọi thông số đọc từ file mô hình đã lưu (train lại với tham số khác thì web tự đổi theo)."""
    rents, users, _ = D.load()
    cfg = ck["config"]
    sizes = [ck["n_in"], *ck["hidden"], 1]
    layers = [{"n_in": a, "n_out": b, "params": a * b + b} for a, b in zip(sizes, sizes[1:])]
    return {"data": {"items": len(items), "users": len(users), "rents": len(rents),
                     "train_users": cfg["n_train"], "val_users": cfg["n_val"], "test_users": cfg["n_test"]},
            "sizes": sizes, "layers": layers, "n_params": ck["n_params"],
            "train": [["Hàm mất mát", "Binary cross-entropy"], ["Tối ưu", f"Adam, tốc độ học {vn(cfg['lr'])}"],
                      ["Batch", f"{cfg['batch_size']} mẫu"],
                      ["Số epoch", f"tối đa {cfg['max_epochs']}, dừng sớm theo validation (patience {cfg['patience']}); "
                                   f"chạy {cfg['epochs_run']}, chọn epoch {cfg['best_epoch']}"],
                      ["Mẫu âm", f"{cfg['num_neg']} mẫu nhãn 0 cho mỗi mẫu nhãn 1"],
                      ["Điều chuẩn L2 (weight decay)", vn(cfg["weight_decay"])]],
            "best_epoch": cfg["best_epoch"],
            "history": [{"epoch": e, "train": round(a, 4), "val": round(b, 4)} for e, a, b in ck["history"]],
            "result": ck["result"], "experiments": experiments()}


MODEL_INFO = None


@app.get("/api/mo-hinh")
def api_model():
    global MODEL_INFO
    MODEL_INFO = MODEL_INFO or model_info()
    return jsonify(MODEL_INFO)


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
    # 1-2. số đo -> mạng MLP -> điểm phù hợp với từng trang phục
    meas = read_measurements()
    profile, prob = customer_scores(meas)
    # 3. lọc theo dịp + loại, xếp theo điểm, kèm size gợi ý
    dip = [o for o in request.form.getlist("dip") if o in D.OCCASIONS]
    loai = [t for t in request.form.getlist("loai") if t in TYPES]
    cands, relaxed = candidates(dip, loai)
    ranked = rank_items(prob, pop)                                     # điểm MLP giảm dần, bằng điểm -> phổ biến hơn trước
    results = [card(k, prob[k], meas) for k in [k for k in ranked if k in set(cands)][:TOP_K]]
    # so sánh MLP với gợi ý phổ biến trên TOÀN BỘ trang phục (nếu theo bộ lọc thì 2 danh sách gần như trùng nhau)
    cmp_mlp = [card(k, prob[k], meas) for k in ranked[:TOP_K]]
    popular = [card(k, prob[k], meas) for k in sorted(ALL, key=lambda k: -pop[k])[:TOP_K]]
    return jsonify(labels=profile_labels(profile),
                   bmi=None if profile["bmi"] != profile["bmi"] else round(profile["bmi"], 1),
                   occ=dip, loai=loai, relaxed=relaxed,
                   has_rounds=all(num(k) for k in ("bust", "waist", "hip")), results=results,
                   cmp_mlp=cmp_mlp, popular=popular, n_items=len(ALL),
                   metrics=ck["result"], n_test=ck["config"]["n_test"],
                   features=model_input(profile))


@app.post("/api/trang-phuc")
def api_catalog():
    """Danh sách toàn bộ trang phục. Nếu khách đã nhập số đo hợp lệ thì kèm điểm MLP và size gợi ý."""
    if validate(request.form):
        return jsonify(items=[card(k) for k in ALL], scored=False)
    meas = read_measurements()
    profile, prob = customer_scores(meas)
    return jsonify(items=[card(k, prob[k], meas) for k in ALL], scored=True, features=model_input(profile))


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=False)
