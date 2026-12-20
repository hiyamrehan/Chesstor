"""Train the 13-class square classifier and export it for the live app (Phase 3: P3-T3, P3-T4).

    pip install -e ".[train]"
    python scripts/make_piece_crops.py data --out data/crops
    python scripts/train_piece_classifier.py data/crops --val-boards B2 --out models/pieces.onnx

Input: ``<crops>/index.csv`` from make_piece_crops.py (dev recordings only). The validation set is whole
**boards** (``--val-boards``), never random crops, so frames of the same game cannot leak between train
and validation (P3-T2). Output: ``pieces.onnx`` (fixed batch of 64 = one board) and ``pieces.onnx.json``
(classes, input size, normalisation, crop version, the boards used, validation accuracy per class). The
script then loads the ONNX file with OpenCV's DNN module, exactly as the server does, and checks it gives
the same answers as PyTorch; it fails if not.

Architectures: ``small`` (default; about 0.35 M parameters, only Conv/BatchNorm/ReLU/MaxPool/Linear layers,
so OpenCV's DNN module can run it) or ``mobilenet`` (torchvision MobileNetV3-small; ``--pretrained``
downloads ImageNet weights: check their licence first). Results on synthetic data or few boards say little:
report accuracy on boards the model never saw, and never tune on held-out recordings (docs/EVALUATION.md).
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

try:
    import torch
    import torch.nn as nn
    from torch.utils.data import DataLoader, Dataset
except ImportError:                                    # pragma: no cover - training is optional
    sys.exit('PyTorch is not installed: pip install -e ".[train]"')

from chesstor.vision.pieces import CLASSES, CROP_H, CROP_VERSION, CROP_W, PieceClassifier

MEAN = (0.485, 0.456, 0.406)
STD = (0.229, 0.224, 0.225)


# --------------------------------------------------------------------------------------------------- data
def read_index(root: Path) -> list[dict]:
    with open(root / "index.csv", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def split_by_board(rows: list[dict], val_boards: list[str]) -> tuple[list[dict], list[dict]]:
    boards = sorted({r["board"] for r in rows})
    if not val_boards:
        if len(boards) < 2:
            sys.exit(f"only one board ({boards}) in the crops: a board-level validation split needs two")
        val_boards = [boards[-1]]
    unknown = set(val_boards) - set(boards)
    if unknown:
        sys.exit(f"--val-boards {sorted(unknown)} not in the crops (boards: {boards})")
    train = [r for r in rows if r["board"] not in val_boards]
    val = [r for r in rows if r["board"] in val_boards]
    return train, val


class Crops(Dataset):
    def __init__(self, root: Path, rows: list[dict], augment: bool):
        self.root, self.rows, self.augment = root, rows, augment
        self.mean = np.asarray(MEAN, np.float32)
        self.std = np.asarray(STD, np.float32)

    def __len__(self) -> int:
        return len(self.rows)

    def _augment(self, img: np.ndarray) -> np.ndarray:
        h, w = img.shape[:2]
        ang, s = random.uniform(-6, 6), random.uniform(0.93, 1.07)
        M = cv2.getRotationMatrix2D((w / 2, h / 2), ang, s)
        M[:, 2] += (random.uniform(-0.05, 0.05) * w, random.uniform(-0.05, 0.05) * h)
        img = cv2.warpAffine(img, M, (w, h), borderMode=cv2.BORDER_CONSTANT)
        if random.random() < 0.5:
            img = img[:, ::-1]
        x = img.astype(np.float32)
        x = x * random.uniform(0.7, 1.3) + random.uniform(-25, 25)            # brightness / contrast
        x = x * np.random.uniform(0.9, 1.1, 3).astype(np.float32)             # colour cast
        if random.random() < 0.3:                                             # glare spot
            cx, cy, r = random.uniform(0, w), random.uniform(0, h), random.uniform(5, 20)
            yy, xx = np.mgrid[:h, :w]
            x += (80 * np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r * r)))[..., None]
        img = np.clip(x, 0, 255).astype(np.uint8)
        if random.random() < 0.3:
            img = cv2.GaussianBlur(img, (3, 3), 0)
        if random.random() < 0.3:
            ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, random.randint(50, 85)])
            img = cv2.imdecode(buf, cv2.IMREAD_COLOR)
        return img

    def __getitem__(self, i: int):
        r = self.rows[i]
        img = cv2.imread(str(self.root / r["path"]))
        if img is None:
            raise FileNotFoundError(self.root / r["path"])
        if img.shape[:2] != (CROP_H, CROP_W):
            img = cv2.resize(img, (CROP_W, CROP_H), interpolation=cv2.INTER_AREA)
        if self.augment:
            img = self._augment(img)
        x = (img[..., ::-1].astype(np.float32) / 255.0 - self.mean) / self.std   # BGR -> RGB, as at runtime
        return torch.from_numpy(np.ascontiguousarray(x.transpose(2, 0, 1))), CLASSES.index(r["class"])


# -------------------------------------------------------------------------------------------------- model
def small_cnn(n_classes: int = len(CLASSES)) -> nn.Module:
    def block(i: int, o: int) -> nn.Sequential:
        return nn.Sequential(nn.Conv2d(i, o, 3, padding=1, bias=False), nn.BatchNorm2d(o),
                             nn.ReLU(inplace=True), nn.MaxPool2d(2))

    return nn.Sequential(block(3, 24), block(24, 48), block(48, 96), block(96, 128), block(128, 160),
                         nn.AdaptiveAvgPool2d(1), nn.Flatten(), nn.Dropout(0.2), nn.Linear(160, n_classes))


def mobilenet(pretrained: bool, n_classes: int = len(CLASSES)) -> nn.Module:
    from torchvision.models import MobileNet_V3_Small_Weights, mobilenet_v3_small

    m = mobilenet_v3_small(weights=MobileNet_V3_Small_Weights.DEFAULT if pretrained else None)
    m.classifier[-1] = nn.Linear(m.classifier[-1].in_features, n_classes)
    return m


# ------------------------------------------------------------------------------------------------ training
def evaluate(model: nn.Module, loader: DataLoader, device: str) -> tuple[float, np.ndarray]:
    model.eval()
    conf = np.zeros((len(CLASSES), len(CLASSES)), np.int64)
    with torch.no_grad():
        for x, y in loader:
            pred = model(x.to(device)).argmax(1).cpu().numpy()
            for t, p in zip(y.numpy(), pred, strict=True):
                conf[t, p] += 1
    return float(np.trace(conf) / max(conf.sum(), 1)), conf


def export(model: nn.Module, path: Path) -> None:
    model.eval().cpu()
    dummy = torch.zeros(64, 3, CROP_H, CROP_W)
    kwargs = {"input_names": ["crops"], "output_names": ["logits"], "opset_version": 13}
    try:
        torch.onnx.export(model, dummy, str(path), dynamo=False, **kwargs)
    except TypeError:                                  # PyTorch < 2.5 has no `dynamo` argument
        torch.onnx.export(model, dummy, str(path), **kwargs)


def check_opencv(model: nn.Module, path: Path, val: Crops) -> float:
    """Max |softmax difference| between PyTorch and OpenCV DNN on one board's worth of validation crops."""
    idx = [i % len(val) for i in range(64)]
    x = torch.stack([val[i][0] for i in idx])
    with torch.no_grad():
        ref = torch.softmax(model(x), 1).numpy()
    net = cv2.dnn.readNetFromONNX(str(path))
    net.setInput(x.numpy())
    out = np.asarray(net.forward(), dtype=np.float64).reshape(64, -1)
    e = np.exp(out - out.max(1, keepdims=True))
    return float(np.abs(e / e.sum(1, keepdims=True) - ref).max())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("crops", help="folder written by make_piece_crops.py")
    ap.add_argument("--out", default="models/pieces.onnx")
    ap.add_argument("--val-boards", default="", help="comma-separated board names held out for validation")
    ap.add_argument("--arch", choices=("small", "mobilenet"), default="small")
    ap.add_argument("--pretrained", action="store_true", help="mobilenet only: start from ImageNet weights")
    ap.add_argument("--epochs", type=int, default=25)
    ap.add_argument("--batch", type=int, default=128)
    ap.add_argument("--lr", type=float, default=2e-3)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--workers", type=int, default=0)
    args = ap.parse_args(argv)

    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    root, out = Path(args.crops), Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = read_index(root)
    train_rows, val_rows = split_by_board(rows, [b for b in args.val_boards.split(",") if b])
    counts = Counter(r["class"] for r in train_rows)
    missing = [c for c in CLASSES if counts[c] == 0]
    print(f"train {len(train_rows)} crops ({len({r['rec_id'] for r in train_rows})} recordings), "
          f"val {len(val_rows)} crops on boards {sorted({r['board'] for r in val_rows})}")
    if missing:
        print(f"WARNING: no training crops for {missing}; the model cannot learn them", file=sys.stderr)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    train = Crops(root, train_rows, augment=True)
    val = Crops(root, val_rows, augment=False)
    tl = DataLoader(train, batch_size=args.batch, shuffle=True, num_workers=args.workers)
    vl = DataLoader(val, batch_size=args.batch, shuffle=False, num_workers=args.workers)
    model = (small_cnn() if args.arch == "small" else mobilenet(args.pretrained)).to(device)
    weights = torch.tensor([1.0 / np.sqrt(max(counts[c], 1)) for c in CLASSES], dtype=torch.float32)
    loss_fn = nn.CrossEntropyLoss(weight=(weights / weights.mean()).to(device), label_smoothing=0.05)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    steps = args.epochs * max(len(tl), 1)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=args.lr, total_steps=steps)

    best, best_state = -1.0, None
    for epoch in range(args.epochs):
        model.train()
        t0, total = time.time(), 0.0
        for x, y in tl:
            opt.zero_grad()
            loss = loss_fn(model(x.to(device)), y.to(device))
            loss.backward()
            opt.step()
            sched.step()
            total += float(loss) * len(y)
        acc, _ = evaluate(model, vl, device)
        print(f"epoch {epoch + 1:2d}  loss {total / max(len(train), 1):.3f}  val acc {acc:.3f}  "
              f"({time.time() - t0:.0f} s)")
        if acc > best:
            best, best_state = acc, {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
    model.load_state_dict(best_state)
    acc, conf = evaluate(model.to(device), vl, device)
    per_class = {c: (float(conf[i, i] / conf[i].sum()) if conf[i].sum() else None)
                 for i, c in enumerate(CLASSES)}
    print("val accuracy per class:", ", ".join(f"{c}={v:.2f}" if v is not None else f"{c}=n/a"
                                               for c, v in per_class.items()))

    export(model, out)
    meta = {"classes": list(CLASSES), "input_w": CROP_W, "input_h": CROP_H, "mean": list(MEAN),
            "std": list(STD), "crop_version": CROP_VERSION, "arch": args.arch, "pretrained": args.pretrained,
            "val_accuracy": acc, "val_accuracy_per_class": per_class,
            "train_boards": sorted({r["board"] for r in train_rows}),
            "val_boards": sorted({r["board"] for r in val_rows}),
            "train_recordings": sorted({r["rec_id"] for r in train_rows}),
            "confusion": conf.tolist(), "torch": torch.__version__, "opencv": cv2.__version__}
    Path(str(out) + ".json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    diff = check_opencv(model.cpu(), out, val)
    PieceClassifier.load(out)                          # the server's loader accepts the files
    print(f"wrote {out} and {out}.json; OpenCV vs PyTorch max softmax difference {diff:.2e}")
    if diff > 1e-3:
        print("ERROR: OpenCV's DNN module disagrees with PyTorch on this export", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
