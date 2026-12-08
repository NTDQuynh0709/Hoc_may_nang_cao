"""Huấn luyện và đánh giá mạng MLP gợi ý trang phục.

  python src/train.py                      # dùng data/costumehub_sim.csv, lưu runs/web_content.pt

Các bước:
  1. Đọc dữ liệu, chia KHÁCH thành 80% train / 20% test. Khách test không xuất hiện lúc train,
     giống khách mới vào web: mô hình chỉ biết số đo của họ.
  2. Tạo mẫu huấn luyện: mỗi lượt thuê là 1 mẫu dương (nhãn 1); với mỗi mẫu dương lấy ngẫu nhiên
     4 trang phục khách CHƯA thuê làm mẫu âm (nhãn 0) - "negative sampling", lấy lại mỗi epoch.
  3. Huấn luyện: mini-batch 256 -> lan truyền thuận -> loss BCE -> lan truyền ngược -> Adam cập nhật.
  4. Đánh giá trên khách test: xếp hạng 80 trang phục theo xác suất, lấy 10 mẫu đầu,
     tính Recall@10 và NDCG@10, so với gợi ý theo độ phổ biến (mọi khách nhận cùng một danh sách).
  5. Lưu mô hình + thông số chuẩn hóa vào runs/web_content.pt cho web dùng.
"""
import argparse
import os
import sys

import numpy as np
import torch
from torch import nn

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data as D  # noqa: E402
from model import ContentMLP  # noqa: E402


# ------------------------------------------------------------------ tạo mẫu huấn luyện

def make_samples(rented, user_vecs, item_X, num_neg, rng):
    """rented: {khách: tập chỉ số trang phục đã thuê}. Trả về X (n, 26) và nhãn y (n,)."""
    n_items = len(item_X)
    X, y = [], []
    for u, pos in rented.items():
        not_rented = np.array([i for i in range(n_items) if i not in pos])
        for i in pos:
            X.append(np.concatenate([user_vecs[u], item_X[i]]))                # mẫu dương
            y.append(1.0)
            for j in rng.choice(not_rented, size=min(num_neg, len(not_rented)), replace=False):
                X.append(np.concatenate([user_vecs[u], item_X[j]]))            # mẫu âm
                y.append(0.0)
    return torch.tensor(np.array(X)), torch.tensor(np.array(y, dtype=np.float32))


# ------------------------------------------------------------------ độ đo

def recall_ndcg_at_10(ranked, targets):
    """ranked: chỉ số trang phục xếp từ cao xuống thấp; targets: các mẫu khách thật sự đã thuê.
    Recall@10 = số mẫu đúng trong top 10 / min(10, số mẫu thật).
    NDCG@10   = như Recall nhưng mẫu đúng đứng càng cao càng được nhiều điểm (chia log2(hạng + 1))."""
    hits = [1.0 if i in targets else 0.0 for i in ranked[:10]]
    dcg = sum(h / np.log2(r + 2) for r, h in enumerate(hits))
    idcg = sum(1 / np.log2(r + 2) for r in range(min(10, len(targets))))
    return sum(hits) / min(10, len(targets)), dcg / idcg


@torch.no_grad()
def score_items(model, user_vec, item_X):
    """Xác suất khách (vector user_vec) hợp với từng trang phục: 1 lần lan truyền thuận cho cả 80 mẫu."""
    x = torch.tensor(np.hstack([np.tile(user_vec, (len(item_X), 1)), item_X]))
    return torch.sigmoid(model(x)).numpy()


# ------------------------------------------------------------------ chương trình chính

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--path", default=os.path.join(D.DATA, "costumehub_sim.csv"))
    p.add_argument("--save", default=os.path.join(D.ROOT, "runs", "web_content.pt"))
    p.add_argument("--hidden", default="32,16,8", help="số nơ-ron các tầng ẩn")
    p.add_argument("--epochs", type=int, default=10, help="test_loss tăng lại sau khoảng 5–10 epoch (overfitting)")
    p.add_argument("--batch-size", type=int, default=256)
    p.add_argument("--lr", type=float, default=0.005, help="tốc độ học của Adam")
    p.add_argument("--weight-decay", type=float, default=1e-5, help="hệ số điều chuẩn L2")
    p.add_argument("--num-neg", type=int, default=4, help="số mẫu âm cho mỗi mẫu dương")
    p.add_argument("--test-ratio", type=float, default=0.2, help="tỉ lệ khách để kiểm tra")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--quiet", action="store_true")
    a = p.parse_args(argv)
    say = (lambda *x: None) if a.quiet else print
    torch.manual_seed(a.seed)
    rng = np.random.default_rng(a.seed)
    hidden = tuple(int(x) for x in a.hidden.split(","))

    # 1. dữ liệu, chia khách train / test
    rents, users, items = D.load(a.path)
    index = {it: k for k, it in enumerate(items["item"])}                  # mã trang phục -> chỉ số 0..79
    rented = rents.groupby("user")["item"].apply(lambda s: {index[i] for i in s}).to_dict()
    all_users = sorted(rented)
    test_users = set(rng.choice(all_users, size=int(len(all_users) * a.test_ratio), replace=False))
    train_r = {u: s for u, s in rented.items() if u not in test_users}
    test_r = {u: s for u, s in rented.items() if u in test_users}

    scaler = D.fit_scaler(users.loc[list(train_r)])                         # chỉ dùng số liệu của khách train
    user_vecs = {u: D.user_vector(users.loc[u], scaler) for u in rented}
    item_X, price_mean, price_std = D.item_matrix(items)
    say(f"Dữ liệu: {len(items)} trang phục, {len(train_r)} khách train, {len(test_r)} khách test, "
        f"{sum(map(len, train_r.values()))} lượt thuê train. Đầu vào MLP: {item_X.shape[1] + D.N_USER_FEATURES} số.")

    # 2-3. huấn luyện
    model = ContentMLP(D.N_USER_FEATURES + D.N_ITEM_FEATURES, hidden)
    say(f"Mạng MLP {D.N_USER_FEATURES + D.N_ITEM_FEATURES} -> {' -> '.join(map(str, hidden))} -> 1, "
        f"{sum(p.numel() for p in model.parameters())} tham số")
    opt = torch.optim.Adam(model.parameters(), lr=a.lr, weight_decay=a.weight_decay)
    loss_fn = nn.BCEWithLogitsLoss()                      # sigmoid + binary cross-entropy
    X_test, y_test = make_samples(test_r, user_vecs, item_X, a.num_neg, np.random.default_rng(a.seed + 1))
    history = []
    for epoch in range(1, a.epochs + 1):
        model.train()
        X, y = make_samples(train_r, user_vecs, item_X, a.num_neg, rng)   # mẫu âm mới mỗi epoch
        perm = torch.randperm(len(y))
        total = 0.0
        for s in range(0, len(y), a.batch_size):
            idx = perm[s:s + a.batch_size]
            loss = loss_fn(model(X[idx]), y[idx])          # lan truyền thuận + tính loss
            opt.zero_grad()
            loss.backward()                                # lan truyền ngược: tính gradient
            opt.step()                                     # Adam cập nhật trọng số
            total += loss.item() * len(idx)
        model.eval()
        with torch.no_grad():
            test_loss = loss_fn(model(X_test), y_test).item()
        history.append((epoch, total / len(y), test_loss))
        say(f"epoch {epoch:2d}  train_loss {total / len(y):.4f}  test_loss {test_loss:.4f}")

    # 4. đánh giá trên khách test, so với gợi ý phổ biến
    pop = np.bincount([i for s in train_r.values() for i in s], minlength=len(items)).astype(float)
    pop_rank = list(np.argsort(-pop))
    res = {"MLP": [], "Phổ biến": []}
    for u, targets in test_r.items():
        res["MLP"].append(recall_ndcg_at_10(list(np.argsort(-score_items(model, user_vecs[u], item_X))), targets))
        res["Phổ biến"].append(recall_ndcg_at_10(pop_rank, targets))
    result = {name: {"Recall@10": float(np.mean([r for r, _ in v])), "NDCG@10": float(np.mean([n for _, n in v]))}
              for name, v in res.items()}
    for name, r in result.items():
        say(f"{name:9s} Recall@10 {r['Recall@10']:.4f}  NDCG@10 {r['NDCG@10']:.4f}  ({len(test_r)} khách test)")

    # 5. lưu mô hình
    os.makedirs(os.path.dirname(os.path.abspath(a.save)), exist_ok=True)
    torch.save({"state": model.state_dict(), "n_in": D.N_USER_FEATURES + D.N_ITEM_FEATURES, "hidden": hidden,
                "scaler": scaler,
                "price_mean": price_mean, "price_std": price_std,
                "item_pop": pop.tolist(), "result": result, "history": history}, a.save)
    say("Đã lưu", a.save)
    return result


if __name__ == "__main__":
    main()
