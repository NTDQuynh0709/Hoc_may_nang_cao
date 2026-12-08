"""GMF, MLP và NeuMF (He et al., 2017, "Neural Collaborative Filtering") + bản có đặc trưng phụ.

Liên hệ môn học:
- Embedding = lớp tuyến tính nhân với vector one-hot của khách / trang phục (Bài 2: z = wᵀx).
- GMF = tích từng phần tử rồi qua 1 nơ-ron: chỉ tạo ranh giới tuyến tính trên
  không gian tích (giống perceptron đơn, Bài 2–3).
- MLP = tầng ẩn ReLU, học quan hệ phi tuyến (giống lý do XOR cần tầng ẩn, Bài 4).
- Đầu ra: 1 nơ-ron, sigmoid + binary cross-entropy (Bài 4).
Các lớp trả về logit; sigmoid nằm trong BCEWithLogitsLoss.

Mở rộng (mlp_f, neumf_f): nhánh MLP nhận thêm đặc trưng của khách (dáng người, chiều cao,
cân nặng, vòng ngực, tuổi) và của trang phục (loại, dịp mặc, giá). Đặc trưng được lưu
trong mô hình dưới dạng buffer, nên forward(u, i) không đổi và checkpoint tự chứa đủ.
"""
import numpy as np
import torch
from torch import nn


GMF_EMB_STD = 0.01   # như bài báo
MLP_EMB_STD = 0.05   # 0.01 làm tín hiệu qua 3 tầng ẩn gần bằng 0: MLP kẹt ở vùng phẳng, early stopping
                     # dừng ngay (HR@10 0.09 trên dữ liệu giả); 0.05 thoát được (0.46). GMF thì tốt nhất ở 0.01.


def _init_embeddings(*embs, std=GMF_EMB_STD):
    for e in embs:
        nn.init.normal_(e.weight, std=std)


def _init_linear(module):
    """Xavier (Glorot) + bias 0, như bài báo gốc. Khởi tạo mặc định của PyTorch cộng với
    embedding rất nhỏ làm toàn bộ ReLU ở tầng cuối 'chết' (đầu ra hằng số, HR@10 = 0)."""
    for m in module.modules():
        if isinstance(m, nn.Linear):
            nn.init.xavier_uniform_(m.weight)
            nn.init.zeros_(m.bias)


class SideFeatures(nn.Module):
    """Đặc trưng phụ của một phía (khách hoặc trang phục): embedding cho cột phân loại,
    giữ nguyên cột số đã chuẩn hóa."""

    def __init__(self, cat, cards, num, emb_dim=4):
        super().__init__()
        self.register_buffer("cat", torch.as_tensor(np.asarray(cat), dtype=torch.long))
        self.register_buffer("num", torch.as_tensor(np.asarray(num), dtype=torch.float32))
        self.embs = nn.ModuleList(nn.Embedding(c, emb_dim) for c in cards)
        _init_embeddings(*self.embs, std=MLP_EMB_STD)
        self.out_dim = emb_dim * len(cards) + self.num.shape[1]

    def forward(self, idx):
        parts = [e(self.cat[idx, j]) for j, e in enumerate(self.embs)]
        if self.num.shape[1]:
            parts.append(self.num[idx])
        return torch.cat(parts, dim=-1)

    @staticmethod
    def spec(feat):
        return None if feat is None else {"cards": list(feat.cards), "n": len(feat.cat),
                                          "n_cat": feat.cat.shape[1], "n_num": feat.num.shape[1],
                                          "encoder": feat.encoder}

    def vector(self, codes, nums):
        """Vector đặc trưng cho một đối tượng mới (không có trong bảng buffer)."""
        parts = [e(torch.as_tensor(codes[j:j + 1])) for j, e in enumerate(self.embs)]
        if self.num.shape[1]:
            parts.append(torch.as_tensor(nums, dtype=torch.float32).unsqueeze(0))
        return torch.cat(parts, dim=-1).squeeze(0)

    @classmethod
    def from_spec(cls, spec):
        """Tạo khung rỗng đúng kích thước; giá trị thật nạp lại từ state_dict."""
        return cls(np.zeros((spec["n"], spec["n_cat"]), np.int64), spec["cards"],
                   np.zeros((spec["n"], spec["n_num"]), np.float32))


class GMF(nn.Module):
    def __init__(self, n_users, n_items, dim=16):
        super().__init__()
        self.user = nn.Embedding(n_users, dim)
        self.item = nn.Embedding(n_items, dim)
        self.out = nn.Linear(dim, 1)
        self.out_dim = dim
        _init_embeddings(self.user, self.item)
        _init_linear(self)

    def features(self, u, i):
        return self.user(u) * self.item(i)

    def forward(self, u, i):
        return self.out(self.features(u, i)).squeeze(-1)


class MLP(nn.Module):
    """layers[0] = tổng kích thước embedding khách + trang phục; các số sau là tầng ẩn.
    layers=(32,) nghĩa là KHÔNG có tầng ẩn (mô hình tuyến tính)."""

    def __init__(self, n_users, n_items, layers=(64, 32, 16, 8), dropout=0.0, user_side=None, item_side=None):
        super().__init__()
        self.user = nn.Embedding(n_users, layers[0] // 2)
        self.item = nn.Embedding(n_items, layers[0] // 2)
        self.user_side, self.item_side = user_side, item_side
        extra = sum(s.out_dim for s in (user_side, item_side) if s is not None)
        dims = [layers[0] + extra, *layers[1:]]
        tower = []
        for a, b in zip(dims[:-1], dims[1:]):
            tower += [nn.Linear(a, b), nn.ReLU()]
            if dropout > 0:
                tower.append(nn.Dropout(dropout))
        self.tower = nn.Sequential(*tower)
        self.out = nn.Linear(dims[-1], 1)
        self.out_dim = dims[-1]
        _init_embeddings(self.user, self.item, std=MLP_EMB_STD)
        _init_linear(self)

    def features(self, u, i):
        parts = [self.user(u), self.item(i)]
        if self.user_side is not None:
            parts.append(self.user_side(u))
        if self.item_side is not None:
            parts.append(self.item_side(i))
        return self.tower(torch.cat(parts, dim=-1))

    def forward(self, u, i):
        return self.out(self.features(u, i)).squeeze(-1)


class NeuMF(nn.Module):
    def __init__(self, n_users, n_items, dim=16, layers=(64, 32, 16, 8), dropout=0.0,
                 user_side=None, item_side=None):
        super().__init__()
        self.gmf = GMF(n_users, n_items, dim)
        self.mlp = MLP(n_users, n_items, layers, dropout, user_side, item_side)
        self.out = nn.Linear(self.gmf.out_dim + self.mlp.out_dim, 1)
        _init_linear(self.out)

    def forward(self, u, i):
        h = torch.cat([self.gmf.features(u, i), self.mlp.features(u, i)], dim=-1)
        return self.out(h).squeeze(-1)

    @torch.no_grad()
    def load_pretrained(self, gmf: GMF, mlp: MLP, alpha=0.5):
        """Khởi tạo từ GMF và MLP đã train (mục 3.4.1 bài báo)."""
        self.gmf.load_state_dict(gmf.state_dict())
        self.mlp.load_state_dict(mlp.state_dict())
        self.out.weight.copy_(torch.cat([alpha * gmf.out.weight, (1 - alpha) * mlp.out.weight], dim=1))
        self.out.bias.copy_(alpha * gmf.out.bias + (1 - alpha) * mlp.out.bias)


class ContentMLP(nn.Module):
    """MLP content-based (bản ĐƠN GIẢN): BỎ embedding theo ID khách/mẫu, chỉ dùng ĐẶC TRƯNG.

    Khác với MLP/NeuMF ở chỗ không có self.user / self.item embedding theo ID, nên:
    - Khách = số đo cơ thể (-> dáng người), mẫu = loại + dịp + giá. Mọi đầu vào đều tường minh.
    - Khách mới chỉ cần nhập số đo là chấm điểm được ngay, KHÔNG cần fold-in.
    Đầu vào: [đặc trưng khách] ⊕ [đặc trưng mẫu] -> tầng ẩn ReLU -> 1 nơ-ron sigmoid -> P(hợp).
    """

    def __init__(self, user_side: SideFeatures, item_side: SideFeatures, hidden=(32, 16, 8), dropout=0.0):
        super().__init__()
        self.user_side, self.item_side = user_side, item_side
        dims = [user_side.out_dim + item_side.out_dim, *hidden]
        tower = []
        for a, b in zip(dims[:-1], dims[1:]):
            tower += [nn.Linear(a, b), nn.ReLU()]
            if dropout > 0:
                tower.append(nn.Dropout(dropout))
        self.tower = nn.Sequential(*tower)
        self.out = nn.Linear(dims[-1], 1)
        _init_linear(self)

    def features(self, u, i):
        return self.tower(torch.cat([self.user_side(u), self.item_side(i)], dim=-1))

    def forward(self, u, i):
        return self.out(self.features(u, i)).squeeze(-1)

    def score_new_user(self, xu, items):
        """Chấm điểm 1 khách mới (vector đặc trưng xu) với các mẫu — không cần ID, không fold-in."""
        parts = [xu.unsqueeze(0).expand(len(items), -1), self.item_side(items)]
        return self.out(self.tower(torch.cat(parts, dim=-1))).squeeze(-1)


MODELS = ("gmf", "mlp", "neumf", "mlp_f", "neumf_f")


def build(name, n_users, n_items, dim=16, layers=(64, 32, 16, 8), dropout=0.0, user_side=None, item_side=None):
    """user_side / item_side: SideFeatures, chỉ dùng cho mlp_f và neumf_f."""
    if name.endswith("_f") and user_side is None and item_side is None:
        raise ValueError(f"{name} cần đặc trưng phụ nhưng dữ liệu không có.")
    if not name.endswith("_f"):
        user_side = item_side = None
    if name == "gmf":
        return GMF(n_users, n_items, dim)
    if name in ("mlp", "mlp_f"):
        return MLP(n_users, n_items, layers, dropout, user_side, item_side)
    if name in ("neumf", "neumf_f"):
        return NeuMF(n_users, n_items, dim, layers, dropout, user_side, item_side)
    raise ValueError(f"Mô hình không hỗ trợ: {name}")
