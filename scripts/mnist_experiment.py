"""MNIST classification experiment.

Trains a small MLP on MNIST for a few epochs, demonstrating:
1) real dataset loading (torchvision),
2) train/val split and accuracy tracking,
3) metric logging via ExperimentTracker.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

import torch
from torch import nn
from torch.utils.data import DataLoader, random_split
from torchvision import datasets, transforms

from myexp_tracker import ExperimentTracker

TRACKER_URL = os.environ.get("TRACKER_URL", "http://localhost:8500")
DATA_DIR = os.environ.get("MNIST_DATA_DIR", "/tmp/mnist_data")


@dataclass
class MNISTConfig:
    hidden_dim: int = 8
    epochs: int = 10
    batch_size: int = 128
    lr: float = 1e-3
    val_fraction: float = 0.6
    seed: int = 42
    project_name: str = "dev_project"


class MLP(nn.Module):
    """Two-layer MLP for MNIST classification."""

    def __init__(self, hidden_dim: int) -> None:
        """Initialize with a single hidden layer of size hidden_dim."""
        super().__init__()
        self.net = nn.Sequential(
            nn.Flatten(),
            nn.Linear(28 * 28, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, 10),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Run forward pass.

        Returns:
            Logits tensor of shape (batch, 10).
        """
        return self.net(x)


def load_data(cfg: MNISTConfig) -> tuple[DataLoader, DataLoader]:
    """Download MNIST and return train/val dataloaders.

    Returns:
        Tuple of (train_loader, val_loader).
    """
    transform = transforms.Compose([transforms.ToTensor(), transforms.Normalize((0.1307,), (0.3081,))])
    full_train = datasets.MNIST(DATA_DIR, train=True, download=True, transform=transform)

    n_val = int(len(full_train) * cfg.val_fraction)
    n_train = len(full_train) - n_val
    train_set, val_set = random_split(
        full_train,
        [n_train, n_val],
        generator=torch.Generator().manual_seed(cfg.seed),
    )

    num_workers = min(2, os.cpu_count() or 1)
    train_loader = DataLoader(
        train_set,
        batch_size=cfg.batch_size,
        shuffle=True,
        num_workers=num_workers,
        pin_memory=True,
        persistent_workers=True,
    )
    val_loader = DataLoader(
        val_set, batch_size=cfg.batch_size, num_workers=num_workers, pin_memory=True, persistent_workers=True
    )
    return train_loader, val_loader


def evaluate(model: nn.Module, loader: DataLoader, loss_fn: nn.Module, device: torch.device) -> tuple[float, float]:
    """Return (mean_loss, accuracy) over loader.

    Returns:
        Tuple of (mean_loss, accuracy) averaged over all samples in loader.
    """
    model.eval()
    total_loss, correct, n = 0.0, 0, 0
    with torch.no_grad():
        for x, y in loader:
            x, y = x.to(device), y.to(device)
            logits = model(x)
            total_loss += loss_fn(logits, y).item() * len(y)
            correct += (logits.argmax(1) == y).sum().item()
            n += len(y)
    return total_loss / n, correct / n


def run_mnist_experiment(cfg: MNISTConfig) -> dict[str, float]:
    """Train MLP on MNIST and return final val_loss and val_acc.

    Returns:
        Dict with keys ``val_loss`` and ``val_acc`` from the final epoch.
    """
    torch.manual_seed(cfg.seed)
    torch.set_num_threads(os.cpu_count() or 1)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    train_loader, val_loader = load_data(cfg)
    model = MLP(cfg.hidden_dim).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=cfg.lr)
    loss_fn = nn.CrossEntropyLoss()

    tracker = ExperimentTracker(TRACKER_URL)
    run_id = None
    try:
        run = tracker.log_run(config=cfg.__dict__, name="mnist_mlp", project_name=cfg.project_name)
        run_id = run.get("id")
    except Exception:
        tracker = None

    metrics: dict[str, float] = {}
    status = "FAILED"
    try:
        train_loss, train_acc = evaluate(model, train_loader, loss_fn, device)
        val_loss, val_acc = evaluate(model, val_loader, loss_fn, device)

        if tracker is not None and run_id is not None:
            try:
                for name, value in [
                    ("train/loss", train_loss),
                    ("train/acc", train_acc),
                    ("val/loss", val_loss),
                    ("val/acc", val_acc),
                ]:
                    tracker.log_metrics(run_id=run_id, metric_name=name, metric_value=value, step=0)
            except Exception:
                print("Failed to log initial metrics to tracker, continuing without tracking.")
                pass

        for epoch in range(1, cfg.epochs + 1):
            model.train()
            train_total_loss, train_correct, train_n = 0.0, 0, 0
            for x, y in train_loader:
                x, y = x.to(device), y.to(device)
                optimizer.zero_grad(set_to_none=True)
                logits = model(x)
                loss = loss_fn(logits, y)
                loss.backward()
                optimizer.step()
                with torch.no_grad():
                    train_total_loss += loss.item() * len(y)
                    train_correct += (logits.argmax(1) == y).sum().item()
                    train_n += len(y)
            train_loss = train_total_loss / train_n
            train_acc = train_correct / train_n

            val_loss, val_acc = evaluate(model, val_loader, loss_fn, device)

            print(
                f"epoch {epoch}/{cfg.epochs}  "
                f"train_loss={train_loss:.4f}  train_acc={train_acc:.4f}  "
                f"val_loss={val_loss:.4f}  val_acc={val_acc:.4f}"
            )

            if tracker is not None and run_id is not None:
                try:
                    for name, value in [
                        ("train/loss", train_loss),
                        ("train/acc", train_acc),
                        ("val/loss", val_loss),
                        ("val/acc", val_acc),
                    ]:
                        tracker.log_metrics(run_id=run_id, metric_name=name, metric_value=value, step=epoch)
                except Exception:
                    pass

            metrics = {"val_loss": val_loss, "val_acc": val_acc}
        status = "FINISHED"
    finally:
        if tracker is not None and run_id is not None:
            try:
                tracker.finish_run(run_id=run_id, status=status)
            except Exception:
                pass

    return metrics


if __name__ == "__main__":
    results = run_mnist_experiment(MNISTConfig())
    print(f"mnist_experiment_complete val_loss={results['val_loss']:.4f} val_acc={results['val_acc']:.4f}")
