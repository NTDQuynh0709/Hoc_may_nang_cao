"""Huấn luyện và đánh giá mạng MLP gợi ý trang phục.

  python src/train.py                      # dùng data/costumehub_sim.csv, lưu runs/web_content.pt

Các bước:
  1. Đọc dữ liệu, chia KHÁCH thành 3 tập: 70% train / 10% validation / 20% test.
     - train      : dùng để cập nhật trọng số.
     - validation : dùng để chọn số epoch (dừng sớm - early stopping).
     - test       : chỉ dùng MỘT LẦN ở cuối để báo cáo kết quả. Khách test không xuất hiện lúc
                    train và lúc chọn epoch, giống khách mới vào web: mô hình chỉ biết số đo của họ.
  2. Tạo mẫu huấn luyện: mỗi lượt thuê là 1 mẫu dương (nhãn 1); với mỗi mẫu dương lấy ngẫu nhiên
     4 trang phục khách CHƯA thuê làm mẫu âm (nhãn 0) - "negative sampling", lấy lại mỗi epoch.
  3. Huấn luyện: mini-batch 256 -> lan truyền thuận -> loss BCE -> lan truyền ngược -> Adam cập nhật.
     Sau mỗi epoch tính val_loss; giữ lại trọng số có val_loss nhỏ nhất, dừng khi val_loss không giảm
     thêm trong `patience` epoch liên tiếp.
  4. Đánh giá trên khách test: xếp hạng 66 trang phục theo điểm, lấy 10 mẫu đầu,
     tính Recall@10 và NDCG@10, so với gợi ý theo độ phổ biến (mọi khách nhận cùng một danh sách).
  5. Lưu mô hình + thông số chuẩn hóa + cấu hình huấn luyện vào runs/web_content.pt cho web dùng.

Tùy chọn cho thí nghiệm so sánh (src/experiments.py):
  --hidden 16   : mặc định, 1 tầng ẩn 16 nơ-ron;  --hidden 32,16,8 : 3 tầng ẩn
  --hidden ""   : không có tầng ẩn = hồi quy logistic (mô hình tuyến tính)
  --no-body     : bỏ số đo (vector khách toàn 0) để xem số đo có giúp ích không
"""
import argparse
import copy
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
    """rented: {khách: tập chỉ số trang phục đã thuê}. Trả về X (n, 27) và nhãn y (n,)."""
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


# ------------------------------------------------------------------ xếp hạng và độ đo

def rank_items(scores, pop):
    """Chỉ số trang phục xếp theo điểm MLP giảm dần. Các mẫu BẰNG ĐIỂM (cùng loại, cùng dịp, cùng giá
    nên vector đầu vào giống hệt nhau) được xếp tiếp theo độ phổ biến trong tập train."""
    return list(np.lexsort((-np.asarray(pop), -np.asarray(scores))))


def recall_ndcg_at_10(ranked, targets):
    """ranked: chỉ số trang phục xếp từ cao xuống thấp; targets: các mẫu khách đã thuê.
    Recall@10 = số mẫu đúng trong top 10 / min(10, số mẫu đã thuê).
    NDCG@10   = như Recall nhưng mẫu đúng đứng càng cao càng được nhiều điểm (chia log2(hạng + 1))."""
    hits = [1.0 if i in targets else 0.0 for i in ranked[:10]]
    dcg = sum(h / np.log2(r + 2) for r, h in enumerate(hits))
    idcg = sum(1 / np.log2(r + 2) for r in range(min(10, len(targets))))
    return sum(hits) / min(10, len(targets)), dcg / idcg


@torch.no_grad()
def score_items(model, user_vec, item_X):
    """Điểm phù hợp (0..1, đầu ra sigmoid) của khách với từng trang phục: 1 lần lan truyền thuận cho mọi mẫu."""
    x = torch.tensor(np.hstack([np.tile(user_vec, (len(item_X), 1)), item_X]))
    return torch.sigmoid(model(x)).numpy()


@torch.no_grad()
def eval_loss(model, loss_fn, X, y):
    model.eval()
    return loss_fn(model(X), y).item()


# ------------------------------------------------------------------ chương trình chính

def split_users(users, val_ratio, test_ratio, rng):
    """Chia danh sách khách thành 3 tập rời nhau (train / validation / test)."""
    users = list(rng.permutation(users))
    n_test, n_val = int(len(users) * test_ratio), int(len(users) * val_ratio)
    return set(users[n_test + n_val:]), set(users[n_test:n_test + n_val]), set(users[:n_test])


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--path", default=os.path.join(D.DATA, "costumehub_sim.csv"))
    p.add_argument("--save", default=os.path.join(D.ROOT, "runs", "web_content.pt"))
    p.add_argument("--hidden", default="16", help='số nơ-ron các tầng ẩn; "" = hồi quy logistic')
    p.add_argument("--max-epochs", type=int, default=50, help="số epoch tối đa")
    p.add_argument("--patience", type=int, default=5, help="dừng khi val_loss không giảm trong ngần này epoch")
    p.add_argument("--batch-size", type=int, default=256)
    p.add_argument("--lr", type=float, default=0.005, help="tốc độ học của Adam")
    p.add_argument("--weight-decay", type=float, default=1e-5, help="hệ số điều chuẩn L2")
    p.add_argument("--num-neg", type=int, default=4, help="số mẫu âm cho mỗi mẫu dương")
    p.add_argument("--val-ratio", type=float, default=0.1, help="tỉ lệ khách validation")
    p.add_argument("--test-ratio", type=float, default=0.2, help="tỉ lệ khách test")
    p.add_argument("--no-body", action="store_true", help="bỏ số đo khách (thí nghiệm so sánh)")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--quiet", action="store_true")
    a = p.parse_args(argv)
    say = (lambda *x: None) if a.quiet else print
    torch.manual_seed(a.seed)
    rng = np.random.default_rng(a.seed)
    hidden = tuple(int(x) for x in a.hidden.split(",") if x.strip())

    # 1. dữ liệu, chia khách train / validation / test
    rents, users, items = D.load(a.path)
    index = {it: k for k, it in enumerate(items["item"])}                  # mã trang phục -> chỉ số 0..65
    rented = rents.groupby("user")["item"].apply(lambda s: {index[i] for i in s}).to_dict()
    tr, va, te = split_users(sorted(rented), a.val_ratio, a.test_ratio, rng)
    train_r = {u: s for u, s in rented.items() if u in tr}
    val_r = {u: s for u, s in rented.items() if u in va}
    test_r = {u: s for u, s in rented.items() if u in te}

    scaler = D.fit_scaler(users.loc[list(train_r)])                         # chỉ dùng số liệu của khách train
    user_vecs = {u: D.user_vector(users.loc[u], scaler) for u in rented}
    if a.no_body:
        user_vecs = {u: np.zeros_like(v) for u, v in user_vecs.items()}
    item_X = D.item_matrix(items)
    n_in = D.N_USER_FEATURES + item_X.shape[1]
    say(f"Dữ liệu: {len(items)} trang phục; khách: {len(train_r)} train, {len(val_r)} validation, {len(test_r)} test; "
        f"{sum(map(len, train_r.values()))} lượt thuê train. Đầu vào MLP: {n_in} số.")

    # 2-3. huấn luyện, dừng sớm theo val_loss
    model = ContentMLP(n_in, hidden)
    n_params = sum(p.numel() for p in model.parameters())
    say(f"Mạng {n_in} -> {' -> '.join(map(str, hidden + (1,)))}, {n_params} tham số")
    opt = torch.optim.Adam(model.parameters(), lr=a.lr, weight_decay=a.weight_decay)
    loss_fn = nn.BCEWithLogitsLoss()                      # sigmoid + binary cross-entropy
    X_val, y_val = make_samples(val_r, user_vecs, item_X, a.num_neg, np.random.default_rng(a.seed + 1))
    history, best, best_state, bad = [], (None, float("inf")), None, 0
    for epoch in range(1, a.max_epochs + 1):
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
        val_loss = eval_loss(model, loss_fn, X_val, y_val)
        history.append((epoch, total / len(y), val_loss))
        mark = ""
        if val_loss < best[1]:
            best, best_state, bad, mark = (epoch, val_loss), copy.deepcopy(model.state_dict()), 0, "  *"
        else:
            bad += 1
        say(f"epoch {epoch:2d}  train_loss {total / len(y):.4f}  val_loss {val_loss:.4f}{mark}")
        if bad >= a.patience:
            say(f"val_loss không giảm trong {a.patience} epoch -> dừng sớm.")
            break
    model.load_state_dict(best_state)                      # trọng số tốt nhất trên validation
    say(f"Chọn mô hình ở epoch {best[0]} (val_loss nhỏ nhất = {best[1]:.4f}).")

    # 4. đánh giá MỘT LẦN trên khách test, so với gợi ý phổ biến
    X_test, y_test = make_samples(test_r, user_vecs, item_X, a.num_neg, np.random.default_rng(a.seed + 2))
    test_loss = eval_loss(model, loss_fn, X_test, y_test)
    pop = np.bincount([i for s in train_r.values() for i in s], minlength=len(items)).astype(float)
    pop_rank = list(np.argsort(-pop, kind="stable"))
    res = {"MLP": [], "Phổ biến": []}
    for u, targets in test_r.items():
        res["MLP"].append(recall_ndcg_at_10(rank_items(score_items(model, user_vecs[u], item_X), pop), targets))
        res["Phổ biến"].append(recall_ndcg_at_10(pop_rank, targets))
    result = {name: {"Recall@10": float(np.mean([r for r, _ in v])), "NDCG@10": float(np.mean([n for _, n in v]))}
              for name, v in res.items()}
    say(f"test_loss {test_loss:.4f}")
    for name, r in result.items():
        say(f"{name:9s} Recall@10 {r['Recall@10']:.4f}  NDCG@10 {r['NDCG@10']:.4f}  ({len(test_r)} khách test)")

    # 5. lưu mô hình + cấu hình (web đọc lại để hiển thị đúng thông số đã dùng)
    config = {"lr": a.lr, "batch_size": a.batch_size, "weight_decay": a.weight_decay, "num_neg": a.num_neg,
              "max_epochs": a.max_epochs, "patience": a.patience, "best_epoch": best[0], "best_val_loss": best[1],
              "epochs_run": len(history), "seed": a.seed, "no_body": a.no_body,
              "n_train": len(train_r), "n_val": len(val_r), "n_test": len(test_r)}
    os.makedirs(os.path.dirname(os.path.abspath(a.save)), exist_ok=True)
    torch.save({"state": model.state_dict(), "n_in": n_in, "hidden": hidden, "n_params": n_params,
                "scaler": scaler,
                "item_pop": pop.tolist(), "result": result, "test_loss": test_loss,
                "history": history, "config": config}, a.save)
    say("Đã lưu", a.save)
    return {**result, "test_loss": test_loss, "val_loss": best[1], "best_epoch": best[0], "history": history,
            "n_params": n_params}


if __name__ == "__main__":
    main()
