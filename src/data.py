"""Đọc dữ liệu tương tác (người dùng, trang phục) + đặc trưng phụ, chia leave-one-out, lấy mẫu âm.

Dữ liệu ngầm (implicit feedback): có tương tác (thuê / yêu thích / đánh giá) = 1,
còn lại chưa biết. Mỗi khách giữ lại tương tác cuối cùng làm test, kế cuối làm
validation, phần còn lại để train (theo thời gian, không xáo ngẫu nhiên).

Đặc trưng phụ (mở rộng của đề tài):
- Khách (Rent the Runway): dáng người, chiều cao, cân nặng, vòng ngực, cỡ cup, tuổi.
- Trang phục: loại (Rent the Runway: category; CostumeHub: loại, dịp mặc, giá thuê).
"""
import ast
import gzip
import json
import os
import re
from dataclasses import dataclass, replace
from typing import Optional

import numpy as np
import pandas as pd


# ---------------------------------------------------------------- đọc file

def _read_jsonl(path):
    opener = gzip.open if str(path).endswith(".gz") else open
    rows = []
    with opener(path, "rt", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                rows.append(ast.literal_eval(line))
    return pd.DataFrame(rows)


def _height_in(s):
    m = re.match(r"\s*(\d+)\s*'\s*(\d+)?", str(s))
    return float(m.group(1)) * 12 + float(m.group(2) or 0) if m else np.nan


def _num(s):
    m = re.search(r"\d+(\.\d+)?", str(s))
    return float(m.group()) if m else np.nan


def load_rtr(path):
    """Rent the Runway (McAuley, UCSD): renttherunway_final_data.json.gz

    Trả về (tương tác, đặc trưng khách, đặc trưng trang phục)."""
    df = _read_jsonl(path)
    df = df.rename(columns={"user_id": "user", "item_id": "item"})
    df["ts"] = pd.to_datetime(df.get("review_date"), errors="coerce")
    df = df.sort_values("ts")

    # thông tin cơ thể là thuộc tính của khách: lấy bản ghi SỚM NHẤT (không dùng thông tin
    # từ lượt thuê dùng để test)
    first = df.groupby("user").first()
    bust = first["bust size"].astype(str).str.extract(r"(\d+)\s*([a-z+/]*)", flags=re.I)
    users = pd.DataFrame({
        "body_type": first["body type"],
        "cup": bust[1].str.lower().replace("", np.nan),
        "height_in": first["height"].map(_height_in),
        "weight_lbs": first["weight"].map(_num),
        "bust_band": pd.to_numeric(bust[0], errors="coerce"),
        "age": pd.to_numeric(first["age"], errors="coerce").where(lambda a: a.between(15, 90)),
    })
    items = pd.DataFrame({"category": df.groupby("item")["category"].first()})
    return df[["user", "item", "ts"]], users, items


def _num_or_nan(v):
    try:
        v = float(v)
        return v if v > 0 else np.nan
    except (TypeError, ValueError):
        return np.nan


def body_shape(bust, waist, hip):
    """Dáng người theo số đo 3 vòng (quy tắc tỉ lệ phổ biến trong thời trang):
    hông lớn hơn ngực > 5 cm -> quả lê; ngực lớn hơn hông > 5 cm -> tam giác ngược;
    eo <= 75% trung bình ngực-hông -> đồng hồ cát; eo >= 85% -> quả táo; còn lại -> chữ nhật."""
    if np.isnan(bust) or np.isnan(waist) or np.isnan(hip):
        return np.nan
    if hip - bust > 5:
        return "quả lê"
    if bust - hip > 5:
        return "tam giác ngược"
    ratio = waist / ((bust + hip) / 2)
    return "đồng hồ cát" if ratio <= 0.75 else "quả táo" if ratio >= 0.85 else "chữ nhật"


def body_profile(height_cm, weight_kg, bust=None, waist=None, hip=None):
    """Suy ra dáng người từ số đo (thiếu số nào thì để trống, mô hình coi là "không rõ").
    Vóc dáng theo chiều cao (nữ Việt Nam): nhỏ nhắn < 155 cm <= trung bình < 165 cm <= cao.
    Thể trạng theo BMI (chuẩn châu Á): mảnh mai < 18,5 <= cân đối < 23 <= đầy đặn.
    Dáng theo 3 vòng: xem body_shape."""
    h, w = _num_or_nan(height_cm), _num_or_nan(weight_kg)
    b, wa, hp = _num_or_nan(bust), _num_or_nan(waist), _num_or_nan(hip)
    bmi = w / (h / 100) ** 2 if not (np.isnan(h) or np.isnan(w)) else np.nan
    voc = np.nan if np.isnan(h) else ("nhỏ nhắn" if h < 155 else "trung bình" if h < 165 else "cao")
    the_trang = np.nan if np.isnan(bmi) else ("mảnh mai" if bmi < 18.5 else "cân đối" if bmi < 23 else "đầy đặn")
    return {"voc_dang": voc, "the_trang": the_trang, "dang_3_vong": body_shape(b, wa, hp),
            "height_cm": h, "weight_kg": w, "bmi": bmi, "bust": b, "waist": wa, "hip": hp}


def load_costumehub(path):
    """CSV do src/export_costumehub.py / simulate_customers.py xuất ra: user,item,ts,kind
    (+ costumehub_items.csv cùng thư mục: đặc trưng trang phục;
     + <tên file>_users.csv nếu có: chiều cao, cân nặng, 3 vòng của khách -> dáng người)."""
    df = pd.read_csv(path)
    df["user"] = df["user"].astype(str)
    df["ts"] = pd.to_datetime(df["ts"], errors="coerce", utc=True).dt.tz_localize(None)
    users = None
    users_path = os.path.splitext(os.path.abspath(path))[0] + "_users.csv"
    if os.path.exists(users_path):
        raw = pd.read_csv(users_path)
        users = pd.DataFrame([body_profile(r.get("height_cm"), r.get("weight_kg"), r.get("bust"), r.get("waist"),
                                           r.get("hip")) for r in raw.to_dict("records")],
                             index=raw["user"].astype(str))
    items = None
    items_path = os.path.join(os.path.dirname(os.path.abspath(path)), "costumehub_items.csv")
    if os.path.exists(items_path):
        raw = pd.read_csv(items_path).set_index("item")
        items = pd.DataFrame({
            "type": raw.get("type"),
            "occasion": raw.get("occasion"),
            "log_price": np.log1p(pd.to_numeric(raw.get("price"), errors="coerce")),
        }, index=raw.index)
    return df[["user", "item", "ts"]], users, items


def load(name, path):
    return {"rtr": load_rtr, "costumehub": load_costumehub}[name](path)


# ---------------------------------------------------------------- đặc trưng phụ

@dataclass
class Features:
    cat: np.ndarray        # (n, số cột phân loại) int64, 0 = không rõ
    cards: list            # số giá trị của từng cột phân loại (tính cả 0)
    num: np.ndarray        # (n, số cột số) float32, đã chuẩn hóa
    names: list
    encoder: Optional[dict] = None   # để mã hóa giá trị của KHÁCH MỚI giống hệt lúc train


def encode_features(meta, ids, fit_rows=None):
    """meta: DataFrame (index = mã gốc). Cột object -> phân loại, cột số -> chuẩn hóa z-score.
    fit_rows: chỉ số các dòng dùng để tính trung bình / độ lệch (chỉ dùng dữ liệu train)."""
    if meta is None or meta.empty:
        return None
    m = meta.reindex(ids)
    m = m[[c for c in m.columns if m[c].notna().any()]]     # bỏ cột trống hoàn toàn
    if m.shape[1] == 0:
        return None
    cats = [c for c in m.columns if not pd.api.types.is_numeric_dtype(m[c])]
    nums = [c for c in m.columns if pd.api.types.is_numeric_dtype(m[c])]
    cat_cols, cards, enc = [], [], {"cats": {}, "nums": {}, "cat_order": cats, "num_order": nums}
    for c in cats:
        codes, uniq = pd.factorize(m[c])          # NaN -> -1
        cat_cols.append(codes + 1)                # 0 = không rõ
        cards.append(len(uniq) + 1)
        enc["cats"][c] = [str(v) for v in uniq]
    rows = slice(None) if fit_rows is None else fit_rows
    num_cols = []
    for c in nums:
        v = m[c].to_numpy(dtype=float)
        fit = v[rows]
        if np.isnan(fit).all():
            fit = v
        mu, sd = np.nanmean(fit), np.nanstd(fit) or 1.0
        num_cols.append(np.nan_to_num((v - mu) / sd, nan=0.0))  # thiếu -> trung bình
        enc["nums"][c] = [float(mu), float(sd)]
    n = len(ids)
    return Features(
        cat=np.stack(cat_cols, 1).astype(np.int64) if cat_cols else np.zeros((n, 0), np.int64),
        cards=cards,
        num=np.stack(num_cols, 1).astype(np.float32) if num_cols else np.zeros((n, 0), np.float32),
        names=cats + nums,
        encoder=enc,
    )


def encode_raw(encoder, values):
    """Mã hóa đặc trưng của một khách mới (dict tên cột -> giá trị) theo đúng bộ mã lúc train.
    Trả về (mã phân loại, giá trị số đã chuẩn hóa); thiếu / lạ -> 0 (= không rõ / trung bình)."""
    codes = []
    for c in encoder["cat_order"]:
        v = values.get(c)
        vals = encoder["cats"][c]
        codes.append(vals.index(str(v)) + 1 if v is not None and str(v) in vals else 0)
    nums = []
    for c in encoder["num_order"]:
        v, (mu, sd) = values.get(c), encoder["nums"][c]
        nums.append(0.0 if v is None or pd.isna(v) else (float(v) - mu) / sd)
    return np.array(codes, dtype=np.int64), np.array(nums, dtype=np.float32)


# ---------------------------------------------------------------- chia dữ liệu

@dataclass
class Dataset:
    n_users: int
    n_items: int
    train: np.ndarray        # (N, 2) cặp (u, i) dương
    val: np.ndarray          # (U_val, 2)  một cặp mỗi khách
    test: np.ndarray         # (U_test, 2)
    train_pos: list          # train_pos[u] = set item đã tương tác trong train
    all_pos: list            # all_pos[u] = set item đã tương tác (train+val+test)
    train_keys: np.ndarray   # khóa u*n_items+i của các cặp train, đã sắp xếp (lấy mẫu âm nhanh)
    item_pop: np.ndarray     # số lượt tương tác của từng item trong train
    user_ids: list           # chỉ số u -> mã khách gốc
    item_ids: list           # chỉ số i -> mã trang phục gốc
    user_feat: Optional[Features] = None
    item_feat: Optional[Features] = None


def _keys(pairs, n_items):
    return np.sort(pairs[:, 0].astype(np.int64) * n_items + pairs[:, 1])


def prepare(df, min_interactions=3, seed=0, user_meta=None, item_meta=None, all_items=False):
    """all_items=True: đưa cả trang phục CHƯA ai thuê (có trong item_meta) vào mô hình, để chúng vẫn
    được chấm điểm qua đặc trưng (loại, dịp, giá) và có thể được gợi ý - giảm cold-start cho mẫu mới."""
    df = df.dropna(subset=["user", "item"]).copy()
    df["ts"] = df["ts"].fillna(pd.Timestamp(0))
    rng = np.random.default_rng(seed)
    df["_tie"] = rng.random(len(df))
    df = df.sort_values(["ts", "_tie"])
    # implicit: thuê lại cùng một mẫu vẫn chỉ tính 1, giữ lần gần nhất
    df = df.drop_duplicates(["user", "item"], keep="last")
    df = df[df.groupby("user")["item"].transform("size") >= min_interactions]
    if df.empty:
        raise ValueError(f"Không còn khách nào có >= {min_interactions} tương tác.")

    user_ids = pd.Index(df["user"].unique())
    item_ids = pd.Index(df["item"].unique())
    if all_items and item_meta is not None:
        item_ids = item_ids.append(pd.Index(item_meta.index.difference(item_ids)))
    df["u"] = user_ids.get_indexer(df["user"])
    df["i"] = item_ids.get_indexer(df["item"])
    df = df.sort_values(["u", "ts", "_tie"])

    from_end = df.groupby("u").cumcount(ascending=False)
    pairs = lambda part: part[["u", "i"]].to_numpy(dtype=np.int64)
    train, val, test = pairs(df[from_end >= 2]), pairs(df[from_end == 1]), pairs(df[from_end == 0])

    n_users, n_items = len(user_ids), len(item_ids)
    train_pos = [set() for _ in range(n_users)]
    for u, i in train:
        train_pos[u].add(i)
    all_pos = [set(s) for s in train_pos]
    for u, i in np.vstack([val, test]):
        all_pos[u].add(i)

    item_pop = np.bincount(train[:, 1], minlength=n_items)
    return Dataset(
        n_users=n_users, n_items=n_items, train=train, val=val, test=test,
        train_pos=train_pos, all_pos=all_pos, train_keys=_keys(train, n_items),
        item_pop=item_pop, user_ids=user_ids.tolist(), item_ids=item_ids.tolist(),
        user_feat=encode_features(user_meta, user_ids),
        item_feat=encode_features(item_meta, item_ids, fit_rows=np.flatnonzero(item_pop > 0)),
    )


def merge_all(ds):
    """Gộp train + val + test để train mô hình đưa lên web (không còn tập đánh giá).
    Nếu không gộp, 2 lượt thuê GẦN NHẤT của mỗi khách sẽ không bao giờ được học."""
    train = np.vstack([ds.train, ds.val, ds.test])
    empty = np.zeros((0, 2), dtype=np.int64)
    return replace(ds, train=train, val=empty, test=empty,
                   train_pos=[set(s) for s in ds.all_pos], train_keys=_keys(train, ds.n_items),
                   item_pop=np.bincount(train[:, 1], minlength=ds.n_items))


# ---------------------------------------------------------------- lấy mẫu âm

def _in_sorted(sorted_keys, q):
    if len(sorted_keys) == 0:
        return np.zeros(np.shape(q), dtype=bool)
    idx = np.searchsorted(sorted_keys, q).clip(max=len(sorted_keys) - 1)
    return sorted_keys[idx] == q


def training_samples(ds, num_neg, rng):
    """Mỗi cặp dương sinh num_neg cặp âm (nhãn 0). Gọi lại mỗi epoch.
    Lấy ngẫu nhiên cả khối bằng numpy, rồi lấy lại những ô trùng item khách đã thuê."""
    pos_u, pos_i = ds.train[:, 0], ds.train[:, 1]
    neg = rng.integers(ds.n_items, size=(len(pos_u), num_neg))
    while True:
        bad = _in_sorted(ds.train_keys, pos_u[:, None] * ds.n_items + neg)
        if not bad.any():
            break
        neg[bad] = rng.integers(ds.n_items, size=int(bad.sum()))
    users = np.concatenate([pos_u, np.repeat(pos_u, num_neg)])
    items = np.concatenate([pos_i, neg.reshape(-1)])
    labels = np.concatenate([np.ones(len(pos_u)), np.zeros(neg.size)]).astype(np.float32)
    return users, items, labels


def eval_candidates(ds, split, num_neg=99, seed=0):
    """Mỗi khách: cột 0 là item thật, num_neg cột sau là item âm KHÔNG trùng nhau
    (giống bài báo NCF)."""
    rng = np.random.default_rng(seed)
    pairs = ds.val if split == "val" else ds.test
    # dữ liệu nhỏ (CostumeHub) có thể không đủ 99 item chưa thuê cho mỗi khách
    num_neg = min(num_neg, ds.n_items - max(len(s) for s in ds.all_pos))
    if num_neg < 1:
        raise ValueError("Có khách đã tương tác với mọi trang phục, không đánh giá được.")
    users = pairs[:, 0]
    cands = np.empty((len(pairs), num_neg + 1), dtype=np.int64)
    for row, (u, i) in enumerate(pairs):
        cands[row, 0] = i
        chosen, seen = [], ds.all_pos[u]
        picked = set()
        while len(chosen) < num_neg:
            for j in rng.integers(ds.n_items, size=2 * num_neg):
                j = int(j)
                if j not in seen and j not in picked:
                    picked.add(j)
                    chosen.append(j)
                    if len(chosen) == num_neg:
                        break
        cands[row, 1:] = chosen
    return users, cands
