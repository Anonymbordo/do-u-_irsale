"""Satır tanıyıcı: küçük CNN + çift yönlü LSTM + CTC (CRNN). ~1.3M parametre, CPU'da hızlı."""
import torch
from torch import nn

from .sentetik import KARAKTERLER


def _blok(i, o):
    return nn.Sequential(nn.Conv2d(i, o, 3, padding=1, bias=False), nn.BatchNorm2d(o), nn.ReLU(inplace=True))


class SatirOkuyucu(nn.Module):
    def __init__(self, sinif: int = len(KARAKTERLER) + 1, gizli: int = 128):
        super().__init__()
        self.cnn = nn.Sequential(
            _blok(1, 32), nn.MaxPool2d(2, 2),                    # 16 x W/2
            _blok(32, 64), nn.MaxPool2d(2, 2),                   # 8 x W/4
            _blok(64, 96), _blok(96, 96), nn.MaxPool2d((2, 1)),  # 4 x W/4
            _blok(96, 128), _blok(128, 128), nn.MaxPool2d((2, 1)),  # 2 x W/4
            nn.Conv2d(128, 160, (2, 1), bias=False), nn.BatchNorm2d(160), nn.ReLU(inplace=True),  # 1 x W/4
            nn.Dropout(0.1),
        )
        self.rnn = nn.LSTM(160, gizli, num_layers=2, bidirectional=True, batch_first=True, dropout=0.1)
        self.cikis = nn.Linear(2 * gizli, sinif)

    def forward(self, x):            # x: B x 1 x 32 x W, 0-1
        f = self.cnn(x - 0.5)        # B x C x 1 x T
        f = f.squeeze(2).permute(0, 2, 1)
        f, _ = self.rnn(f)
        return self.cikis(f)         # B x T x sinif (logit)
