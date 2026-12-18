"""Mạng nơ-ron perceptron nhiều lớp (MLP) dự đoán khách có thuê trang phục không (đầu ra dùng làm điểm phù hợp để xếp hạng).

    đầu vào x = [đặc trưng khách (17 số) ; kiểu dáng trang phục (10 số)]  -> 27 số
    tầng ẩn   : h = ReLU(W1·x + b1)      16 nơ-ron   (27·16 + 16 = 448 tham số)
    đầu ra    : ŷ = sigmoid(w2·h + b2)    1 nơ-ron   (16 + 1 = 17 tham số)  = điểm phù hợp

Tổng 465 tham số. Có thể truyền hidden khác, ví dụ (32, 16, 8) cho 3 tầng ẩn, hoặc () cho hồi quy logistic.

Huấn luyện bằng binary cross-entropy + lan truyền ngược + Adam (xem train.py).
Mô hình trả về z (logit, trước sigmoid); hàm BCEWithLogitsLoss tự áp sigmoid khi tính loss,
còn khi gợi ý thì gọi torch.sigmoid(z) để ra điểm phù hợp trong (0, 1).
"""
import torch
from torch import nn


class ContentMLP(nn.Module):
    def __init__(self, n_in, hidden=(16,)):
        super().__init__()
        layers, prev = [], n_in
        for h in hidden:                               # mỗi tầng ẩn: Linear rồi ReLU
            layers += [nn.Linear(prev, h), nn.ReLU()]
            prev = h
        layers.append(nn.Linear(prev, 1))              # nơ-ron đầu ra
        self.net = nn.Sequential(*layers)
        for m in self.net:                             # khởi tạo Xavier, bias = 0 (tránh ReLU "chết")
            if isinstance(m, nn.Linear):
                nn.init.xavier_uniform_(m.weight)
                nn.init.zeros_(m.bias)

    def forward(self, x):
        return self.net(x).squeeze(-1)


def load_model(path):
    """Nạp mô hình đã train (file .pt do train.py lưu). Trả về (mô hình, thông tin kèm theo)."""
    ck = torch.load(path, map_location="cpu", weights_only=False)
    model = ContentMLP(ck["n_in"], tuple(ck["hidden"]))
    model.load_state_dict(ck["state"])
    model.eval()
    return model, ck
