"""HR@K và NDCG@K.

Hai kiểu đánh giá:
- sampled: xếp hạng item thật giữa 99 item âm lấy ngẫu nhiên (như bài báo NCF gốc).
- full:    xếp hạng item thật giữa TOÀN BỘ item khách chưa tương tác. Krichene & Rendle (2020)
           chỉ ra kiểu sampled có thể đảo thứ hạng giữa các mô hình, nên báo cáo cả hai.
Với 1 item thật mỗi khách, HR@K của kiểu full cũng chính là Recall@K.
"""
import numpy as np


def rank_of_positive(scores):
    """scores: (n_users, 1 + num_neg), cột 0 là item thật. Hạng (0 = đứng đầu).
    Điểm bằng nhau tính một nửa, để baseline nhiều điểm trùng không được lợi."""
    scores = np.asarray(scores)
    pos, neg = scores[:, :1], scores[:, 1:]
    return (neg > pos).sum(axis=1) + 0.5 * (neg == pos).sum(axis=1)


def from_ranks(ranks, k=10, prefix=""):
    ranks = np.asarray(ranks, dtype=float)
    return {
        f"{prefix}HR@{k}": float(np.mean(ranks < k)),
        f"{prefix}NDCG@{k}": float(np.mean(np.where(ranks < k, 1.0 / np.log2(ranks + 2), 0.0))),
    }


def evaluate(scores, k=10):
    return from_ranks(rank_of_positive(scores), k)


def full_ranks(score_fn, pairs, exclude, n_items, chunk=512):
    """score_fn(users) -> (len(users), n_items) điểm của mọi item.
    exclude(u) -> danh sách item bỏ khỏi xếp hạng (đã thuê trong train, item validation...)."""
    ranks = []
    for s in range(0, len(pairs), chunk):
        users, pos = pairs[s:s + chunk, 0], pairs[s:s + chunk, 1]
        sc = np.asarray(score_fn(users), dtype=np.float64)
        rows = np.arange(len(users))
        pos_sc = sc[rows, pos].copy()
        for r, u in enumerate(users):
            ex = list(exclude(u))
            if ex:
                sc[r, ex] = -np.inf
        sc[rows, pos] = pos_sc                     # item thật không bao giờ bị loại
        greater = (sc > pos_sc[:, None]).sum(axis=1)
        ties = (sc == pos_sc[:, None]).sum(axis=1) - 1
        ranks.append(greater + 0.5 * ties)
    return np.concatenate(ranks) if ranks else np.zeros(0)
