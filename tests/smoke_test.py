"""Kiểm tra nhanh toàn bộ quy trình (vài giây), không đụng tới data/ và runs/ của dự án.

  python tests/smoke_test.py

Kiểm tra:
  1. Dữ liệu giả có quy luật rõ (khách CAO thuê đồ DÀI, khách THẤP thuê đồ NGẮN/MIDI):
     mạng MLP phải học được quy luật -> thắng hẳn gợi ý phổ biến, khách cao được gợi ý chủ yếu đồ dài.
  2. Dữ liệu của đề tài (data/) -> train -> mở web (Flask test client) -> gợi ý có size, danh sách đủ mẫu.
"""
import os
import sys
import tempfile

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
import data as D  # noqa: E402
import train  # noqa: E402
from model import load_model  # noqa: E402


def make_synthetic(folder, n_users=300, seed=0):
    """40 mẫu ngắn/midi + 40 mẫu dài; khách cao >= 160 cm thuê đồ dài 90%, còn lại thuê đồ ngắn 90%."""
    rng = np.random.default_rng(seed)
    rows = []
    for k in range(80):
        short = k < 40
        rows.append({"item": k, "type": "Váy tiệc", "style": "Váy tiệc", "occasion": "Dạ tiệc, sự kiện",
                     "name": "mẫu", "image": "", "status": "Còn trống",
                     "phom": "xòe chữ A" if short else "ôm", "do_dai": "ngắn/midi" if short else "dài",
                     "vai": ["hở vai", "có tay"][k % 2], "chat_lieu": ["dày/cứng", "mềm/rủ"][(k // 2) % 2]})
    pd.DataFrame(rows).to_csv(os.path.join(folder, "costumehub_items.csv"), index=False)
    rents, bodies = [], []
    for u in range(n_users):
        h = float(rng.normal(160, 7))
        bodies.append((f"u{u}", round(h, 1), round(h - 110 + rng.normal(0, 4), 1)))
        own = range(40, 80) if h >= 160 else range(0, 40)
        for _ in range(6):
            i = int(rng.choice(own)) if rng.random() < 0.9 else int(rng.integers(0, 80))
            rents.append((f"u{u}", i))
    pd.DataFrame(rents, columns=["user", "item"]).to_csv(os.path.join(folder, "sim.csv"), index=False)
    pd.DataFrame(bodies, columns=["user", "height_cm", "weight_kg"]).to_csv(os.path.join(folder, "sim_users.csv"), index=False)
    return os.path.join(folder, "sim.csv")


def main():
    tmp = tempfile.mkdtemp(prefix="mlp_smoke_")

    # 1. dữ liệu giả có quy luật
    path = make_synthetic(tmp)
    ck_path = os.path.join(tmp, "m.pt")
    res = train.main(["--path", path, "--save", ck_path, "--quiet"])
    print(f"Dữ liệu giả: MLP Recall@10 {res['MLP']['Recall@10']:.3f}, phổ biến {res['Phổ biến']['Recall@10']:.3f}")
    assert res["MLP"]["Recall@10"] > res["Phổ biến"]["Recall@10"] + 0.05, "MLP không học được quy luật"

    model, ck = load_model(ck_path)
    items = D.load_items(os.path.join(tmp, "costumehub_items.csv"))
    item_X = D.item_matrix(items)
    for h, want in ((175, "dài"), (148, "ngắn/midi")):
        prob = train.score_items(model, D.user_vector(D.body_profile(h, h - 110), ck["scaler"]), item_X)
        top = items.loc[np.argsort(-prob)[:10], "do_dai"]
        print(f"  khách cao {h} cm: {(top == want).sum()}/10 gợi ý là đồ {want}")
        assert (top == want).sum() >= 8, f"khách {h} cm phải được gợi ý chủ yếu {want}"

    # 2. dữ liệu của đề tài + web
    sim = os.path.join(D.DATA, "costumehub_sim.csv")
    web_ck = os.path.join(tmp, "web.pt")
    res = train.main(["--path", sim, "--save", web_ck, "--quiet"])
    print(f"Dữ liệu demo: MLP Recall@10 {res['MLP']['Recall@10']:.3f}, phổ biến {res['Phổ biến']['Recall@10']:.3f}")
    assert res["MLP"]["Recall@10"] > res["Phổ biến"]["Recall@10"], "MLP phải hơn gợi ý phổ biến trên dữ liệu demo"

    os.environ["WEB_MODEL"] = web_ck
    sys.path.insert(0, os.path.join(ROOT, "web"))
    import app  # noqa: E402
    client = app.app.test_client()
    assert client.get("/").status_code == 200
    r = client.post("/api/goi-y", data={"height": "158", "weight": "50"}).get_json()
    assert len(r["results"]) == app.TOP_K and r["results"][0]["size"], "phải có 9 gợi ý, mỗi mẫu có size gợi ý"
    assert all(len(c["shape"]) == 4 for c in r["results"]), "mỗi mẫu phải có 4 thuộc tính kiểu dáng"
    assert client.get("/api/mo-hinh").status_code == 200, "tab mô hình phải chạy"
    cat = client.post("/api/trang-phuc", data={}).get_json()
    assert len(cat["items"]) == len(app.ALL) and not cat["scored"], "danh sách phải đủ mọi trang phục"
    assert client.post("/api/goi-y", data={"height": "abc"}).status_code == 400, "số đo sai phải bị từ chối"
    print("OK: mọi kiểm tra đều qua. Thư mục tạm:", tmp)


if __name__ == "__main__":
    main()
