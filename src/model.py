"""Mạng nơ-ron perceptron nhiều lớp (MLP) dự đoán khách có hợp với trang phục không.

    đầu vào x = [đặc trưng khách (17 số) ; đặc trưng trang phục (9 số)]   -> 26 số
    tầng ẩn 1 : h1 = ReLU(W1·x  + b1)    32 nơ-ron
    tầng ẩn 2 : h2 = ReLU(W2·h1 + b2)    16 nơ-ron
    tầng ẩn 3 : h3 = ReLU(W3·h2 + b3)     8 nơ-ron
    đầu ra    : ŷ  = sigmoid(w·h3 + b)    1 nơ-ron = xác suất khách hợp / sẽ thuê mẫu này

Huấn luyện bằng binary cross-entropy + lan truyền ngược + Adam (xem train.py).
Mô hình trả về z (logit, trước sigmoid); hàm BCEWithLogitsLoss tự áp sigmoid khi tính loss,
còn khi gợi ý thì gọi torch.sigmoid(z) để ra xác suất.
"""
import torch
from torch import nn


class ContentMLP(nn.Module):
    def __init__(self, n_in, hidden=(32, 16, 8)):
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
