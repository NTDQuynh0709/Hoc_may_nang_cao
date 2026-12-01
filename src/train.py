"""Huấn luyện và đánh giá GMF / MLP / NeuMF (+ bản có đặc trưng phụ) / baseline phổ biến.

Ví dụ:
  python src/train.py --data rtr --path data/renttherunway_final_data.json.gz --model pop
  python src/train.py --data rtr --path data/renttherunway_final_data.json.gz --model gmf --save runs/gmf.pt
  python src/train.py --data rtr --path data/renttherunway_final_data.json.gz --model neumf \
      --pretrain-gmf runs/gmf.pt --pretrain-mlp runs/mlp.pt --lr 0.0005 --save runs/neumf.pt
  python src/train.py --data rtr --path ... --model neumf_f --save runs/neumf_f.pt   # + số đo, loại đồ

Mô hình để đưa lên web: thêm --full (train trên TOÀN BỘ dữ liệu, số epoch cố định, không đánh giá):
  python src/train.py --data costumehub --path data/costumehub_interactions.csv --model neumf --full --epochs 8 --save runs/web.pt
"""
import argparse
import csv
import os
import sys
import time

import numpy as np
import torch
from torch import nn

sys.path.insert(0, os.path.dirname(__file__))
import data as D  # noqa: E402
import metrics as M  # noqa: E402
from model import GMF, MLP, MODELS, SideFeatures, build  # noqa: E402


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data", choices=["rtr", "costumehub"], required=True)
    p.add_argument("--path", required=True)
    p.add_argument("--model", choices=["pop", *MODELS], default="neumf")
    p.add_argument("--min-interactions", type=int, default=3)
    p.add_argument("--dim", type=int, default=16, help="kích thước embedding GMF")
    p.add_argument("--layers", default="64,32,16,8", help="kích thước các tầng MLP (số đầu = embedding)")
    p.add_argument("--dropout", type=float, default=0.0)
    p.add_argument("--num-neg", type=int, default=4, help="số mẫu âm cho mỗi mẫu dương khi train")
    p.add_argument("--epochs", type=int, default=20)
    p.add_argument("--batch-size", type=int, default=256)
    p.add_argument("--lr", type=float, default=0.001)
    p.add_argument("--weight-decay", type=float, default=0.0)
    p.add_argument("--patience", type=int, default=3, help="early stopping theo NDCG validation")
    p.add_argument("--topk", type=int, default=10)
    p.add_argument("--pretrain-gmf")
    p.add_argument("--pretrain-mlp")
    p.add_argument("--full", action="store_true",
                   help="train trên toàn bộ dữ liệu (cho web), không chia val/test, không early stopping")
    p.add_argument("--no-full-eval", action="store_true", help="bỏ đánh giá trên toàn bộ item (nhanh hơn)")
    p.add_argument("--no-user-features", action="store_true",
                   help="mô hình *_f chỉ dùng đặc trưng trang phục, bỏ số đo khách (để so sánh)")
    p.add_argument("--save", help="đường dẫn lưu checkpoint tốt nhất (.pt)")
    p.add_argument("--log", help="CSV ghi loss/metric từng epoch (mặc định cạnh --save)")
    p.add_argument("--seed", type=int, default=42, help="seed khởi tạo trọng số + lấy mẫu âm khi train")
    p.add_argument("--data-seed", type=int, default=0,
                   help="seed chia dữ liệu + chọn ứng viên đánh giá (giữ cố định khi so sánh mô hình)")
    p.add_argument("--quiet", action="store_true")
    return p.parse_args(argv)


def sides_of(ds):
    us = SideFeatures(ds.user_feat.cat, ds.user_feat.cards, ds.user_feat.num) if ds.user_feat else None
    it = SideFeatures(ds.item_feat.cat, ds.item_feat.cards, ds.item_feat.num) if ds.item_feat else None
    return us, it


@torch.no_grad()
def score_candidates(model, users, cands, device, batch=8192):
    model.eval()
    n, c = cands.shape
    u = torch.as_tensor(np.repeat(users, c), device=device)
    i = torch.as_tensor(cands.reshape(-1), device=device)
    out = torch.cat([model(u[s:s + batch], i[s:s + batch]) for s in range(0, len(u), batch)])
    return out.view(n, c).cpu().numpy()


def model_score_all(model, n_items, device):
    @torch.no_grad()
    def fn(users):
        model.eval()
        items = torch.arange(n_items, device=device)
        u = torch.as_tensor(np.repeat(users, n_items), device=device)
        return model(u, items.repeat(len(users))).view(len(users), n_items).cpu().numpy()
    return fn


def full_eval(ds, score_fn, k):
    """Xếp hạng item test giữa mọi item, bỏ item khách đã thuê trong train và item validation."""
    val_item = np.full(ds.n_users, -1)
    val_item[ds.val[:, 0]] = ds.val[:, 1]

    def exclude(u):
        ex = ds.train_pos[u]
        return ex | {val_item[u]} if val_item[u] >= 0 else ex

    return M.from_ranks(M.full_ranks(score_fn, ds.test, exclude, ds.n_items, chunk=64), k, prefix="full_")


def candidate_loss(logits):
    """BCE trên tập ứng viên: cột 0 nhãn 1, còn lại nhãn 0 (để vẽ train/val loss)."""
    t = torch.as_tensor(logits)
    y = torch.zeros_like(t)
    y[:, 0] = 1
    return nn.functional.binary_cross_entropy_with_logits(t, y).item()


def load_checkpoint(path, device="cpu"):
    ckpt = torch.load(path, map_location=device, weights_only=False)
    a, spec = ckpt["args"], ckpt.get("feat_spec") or {}
    us = SideFeatures.from_spec(spec["user"]) if spec.get("user") else None
    it = SideFeatures.from_spec(spec["item"]) if spec.get("item") else None
    model = build(a["model"], ckpt["n_users"], ckpt["n_items"], a["dim"],
                  tuple(int(x) for x in a["layers"].split(",")), a["dropout"], us, it)
    model.load_state_dict(ckpt["state"])
    return model, ckpt


def main(argv=None):
    args = parse_args(argv)
    say = (lambda *x, **k: None) if args.quiet else print
    torch.manual_seed(args.seed)
    rng = np.random.default_rng(args.seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    layers = tuple(int(x) for x in args.layers.split(","))
    k = args.topk

    t0 = time.time()
    interactions, user_meta, item_meta = D.load(args.data, args.path)
    # CostumeHub: đưa mọi mẫu trong kho vào mô hình (kể cả mẫu chưa ai thuê)
    ds = D.prepare(interactions, args.min_interactions, args.data_seed, user_meta, item_meta,
                   all_items=args.data == "costumehub")
    say(f"Dữ liệu: {ds.n_users} khách, {ds.n_items} trang phục, {len(ds.train)} tương tác train "
        f"(độ thưa {1 - (len(ds.train) + 2 * ds.n_users) / (ds.n_users * ds.n_items):.4%}) "
        f"- {time.time() - t0:.1f}s")
    if args.full:
        ds = D.merge_all(ds)
        say(f"--full: train trên toàn bộ {len(ds.train)} tương tác, {args.epochs} epoch, không đánh giá.")
    else:
        val_u, val_c = D.eval_candidates(ds, "val", seed=args.data_seed)
        test_u, test_c = D.eval_candidates(ds, "test", seed=args.data_seed + 1)

    if args.model == "pop":
        if args.full:
            raise SystemExit("--full không áp dụng cho baseline phổ biến.")
        res = {s: M.evaluate(ds.item_pop[c].astype(float), k) for s, c in (("val", val_c), ("test", test_c))}
        if not args.no_full_eval:
            res["test"].update(full_eval(ds, lambda us: np.tile(ds.item_pop.astype(float), (len(us), 1)), k))
        say("val", res["val"])
        say("test", res["test"])
        return {"model": "pop", "val": res["val"], "test": res["test"], "epochs": 0, "best_epoch": 0,
                "seconds": 0.0, "params": 0}

    us, it = sides_of(ds) if args.model.endswith("_f") else (None, None)
    if args.no_user_features:
        us = None
    model = build(args.model, ds.n_users, ds.n_items, args.dim, layers, args.dropout, us, it).to(device)
    if args.model == "neumf" and args.pretrain_gmf and args.pretrain_mlp:
        g, _ = load_checkpoint(args.pretrain_gmf)
        m, _ = load_checkpoint(args.pretrain_mlp)
        assert isinstance(g, GMF) and isinstance(m, MLP), "pretrain phải là checkpoint GMF và MLP"
        model.load_pretrained(g, m)
        say("Đã khởi tạo NeuMF từ GMF + MLP đã train.")

    t_start = time.time()
    # Weight decay của Adam cộng λ·θ vào gradient của MỌI dòng embedding ở mỗi bước, kể cả dòng không có
    # trong batch; Adam chuẩn hóa bước nên các dòng đó bị kéo về 0 khoảng lr mỗi bước, bất kể λ nhỏ cỡ nào
    # (GMF seed 3 từng sập về toàn 0). Vì vậy: embedding không dùng weight decay của Adam, thay bằng phạt L2
    # trên đúng các dòng được tra trong batch (cộng vào loss); các tầng Linear vẫn dùng weight decay.
    embs = [m for m in model.modules() if isinstance(m, nn.Embedding)]
    emb_ids = {id(p) for m in embs for p in m.parameters()}
    opt = torch.optim.Adam([
        {"params": [p for p in model.parameters() if id(p) not in emb_ids], "weight_decay": args.weight_decay},
        {"params": [p for p in model.parameters() if id(p) in emb_ids], "weight_decay": 0.0},
    ], lr=args.lr)
    looked_up = []
    hooks = [m.register_forward_hook(lambda m_, _inp, out: looked_up.append(out) if m_.training else None)
             for m in embs]
    loss_fn = nn.BCEWithLogitsLoss()
    key = f"NDCG@{k}"
    best, best_state, bad, history = -1.0, None, 0, []

    for epoch in range(1, args.epochs + 1):
        t0 = time.time()
        model.train()
        u, i, y = D.training_samples(ds, args.num_neg, rng)
        perm = rng.permutation(len(y))
        u, i, y = (torch.as_tensor(a[perm], device=device) for a in (u, i, y))
        total = 0.0
        for s in range(0, len(y), args.batch_size):       # mini-batch: forward -> loss -> backward -> cập nhật
            sl = slice(s, s + args.batch_size)
            looked_up.clear()
            loss = loss_fn(model(u[sl], i[sl]), y[sl])
            if args.weight_decay:                              # L2 trên các embedding của batch
                loss = loss + args.weight_decay * sum(e.pow(2).sum(-1).mean() for e in looked_up)
            opt.zero_grad()
            loss.backward()
            opt.step()
            total += loss.item() * len(y[sl])
        row = {"epoch": epoch, "train_loss": total / len(y)}

        if args.full:
            history.append(row)
            say(f"epoch {epoch:2d}  train_loss {row['train_loss']:.4f}  ({time.time() - t0:.1f}s)")
            best_state = {kk: v.detach().cpu().clone() for kk, v in model.state_dict().items()}
            continue

        val_scores = score_candidates(model, val_u, val_c, device)
        res = M.evaluate(val_scores, k)
        row.update({"val_loss": candidate_loss(val_scores), **res})
        history.append(row)
        say(f"epoch {epoch:2d}  train_loss {row['train_loss']:.4f}  val_loss {row['val_loss']:.4f}  "
            + "  ".join(f"{kk} {v:.4f}" for kk, v in res.items()) + f"  ({time.time() - t0:.1f}s)")

        if res[key] > best:
            best, bad = res[key], 0
            best_state = {kk: v.detach().cpu().clone() for kk, v in model.state_dict().items()}
        else:
            bad += 1
            if bad >= args.patience:
                say(f"Early stopping: {key} validation không tăng sau {args.patience} epoch.")
                break

    model.load_state_dict(best_state)
    for h in hooks:
        h.remove()
    test, val_best = None, None
    if not args.full:
        test = M.evaluate(score_candidates(model, test_u, test_c, device), k)
        if not args.no_full_eval:
            test.update(full_eval(ds, model_score_all(model, ds.n_items, device), k))
        val_best = max(history, key=lambda r: r[key])
        say("test", test)

    if args.save:
        os.makedirs(os.path.dirname(os.path.abspath(args.save)), exist_ok=True)
        torch.save({
            "args": vars(args), "state": best_state, "n_users": ds.n_users, "n_items": ds.n_items,
            "user_ids": ds.user_ids, "item_ids": ds.item_ids,
            "feat_spec": {"user": SideFeatures.spec(ds.user_feat) if us else None,
                          "item": SideFeatures.spec(ds.item_feat) if it else None},
            "seen": [sorted(s) for s in (ds.train_pos if args.full else ds.all_pos)],
            "item_pop": ds.item_pop.tolist(), "full": args.full,
            "val_best": best, "test": test,
        }, args.save)
        say("Đã lưu", args.save)

    log = args.log or (os.path.splitext(args.save)[0] + "_log.csv" if args.save else None)
    if log and history:
        with open(log, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(history[-1]))
            w.writeheader()
            w.writerows(history)

    return {"model": args.model, "test": test, "epochs": len(history),
            "best_epoch": history.index(val_best) + 1 if val_best else len(history),
            "val": {kk: val_best[kk] for kk in (f"HR@{k}", key)} if val_best else None,
            "seconds": round(time.time() - t_start, 1),
            "params": sum(p.numel() for p in model.parameters())}


if __name__ == "__main__":
    main()
