"""Function approximation experiment.

Trains a small MLP to approximate f(x) = x * sin(5 * pi * x) on [-1, 1],
demonstrating:
1) synthetic dataset generation,
2) train/val split and MSE tracking,
3) metric logging via ExperimentTracker.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass

import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset, random_split

from esp_experiments.tracker.tracker import ExperimentTracker

TRACKER_URL = os.environ.get("TRACKER_URL", "http://localhost:8500")


@dataclass
class FuncApproxConfig:
    hidden_dim: int = 64
    n_layers: int = 3
    n_samples: int = 2000
    epochs: int = 500
    batch_size: int = 256
    lr: float = 1e-3
    val_fraction: float = 0.2
    seed: int = 42


def target(x: torch.Tensor) -> torch.Tensor:
    """Ground-truth function: x * sin(5 * pi * x).

    Returns:
        Tensor of the same shape as x.
    """
    return x * torch.sin(5 * math.pi * x)


class MLP(nn.Module):
    """Fully-connected network with tanh activations for smooth function fitting."""

    def __init__(self, hidden_dim: int, n_layers: int) -> None:
        """Build network with n_layers hidden layers of size hidden_dim."""
        super().__init__()
        layers: list[nn.Module] = [nn.Linear(1, hidden_dim), nn.Tanh()]
        for _ in range(n_layers - 1):
            layers += [nn.Linear(hidden_dim, hidden_dim), nn.Tanh()]
        layers.append(nn.Linear(hidden_dim, 1))
        self.net = nn.Sequential(*layers)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Run forward pass.

        Returns:
            Output tensor of shape (batch, 1).
        """
        return self.net(x)


def make_dataset(cfg: FuncApproxConfig) -> tuple[DataLoader, DataLoader]:
    """Generate samples and return train/val dataloaders.

    Returns:
        Tuple of (train_loader, val_loader).
    """
    torch.manual_seed(cfg.seed)
    x = torch.rand(cfg.n_samples, 1) * 2 - 1
    y = target(x)

    dataset = TensorDataset(x, y)
    n_val = int(len(dataset) * cfg.val_fraction)
    n_train = len(dataset) - n_val
    train_set, val_set = random_split(
        dataset,
        [n_train, n_val],
        generator=torch.Generator().manual_seed(cfg.seed),
    )
    train_loader = DataLoader(train_set, batch_size=cfg.batch_size, shuffle=True)
    val_loader = DataLoader(val_set, batch_size=cfg.batch_size)
    return train_loader, val_loader


def evaluate(model: nn.Module, loader: DataLoader, device: torch.device) -> float:
    """Return mean MSE over loader.

    Returns:
        Mean squared error averaged over all samples in loader.
    """
    model.eval()
    loss_fn = nn.MSELoss()
    total, n = 0.0, 0
    with torch.no_grad():
        for x, y in loader:
            x, y = x.to(device), y.to(device)
            total += loss_fn(model(x), y).item() * len(x)
            n += len(x)
    return total / n


def run_function_approx_experiment(cfg: FuncApproxConfig) -> dict[str, float]:
    """Train MLP to approximate f(x) = x*sin(5*pi*x) and return final losses.

    Returns:
        Dict with keys ``train_mse`` and ``val_mse`` from the final epoch.
    """
    torch.manual_seed(cfg.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    train_loader, val_loader = make_dataset(cfg)
    model = MLP(cfg.hidden_dim, cfg.n_layers).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=cfg.lr)
    loss_fn = nn.MSELoss()

    tracker = ExperimentTracker(TRACKER_URL)
    run_id = None
    try:
        run = tracker.log_run(config=cfg.__dict__, name="function_approx")
        run_id = run.get("id")
    except Exception:
        tracker = None

    log_every = max(1, cfg.epochs // 10)
    metrics: dict[str, float] = {}
    status = "FAILED"
    try:
        for epoch in range(1, cfg.epochs + 1):
            model.train()
            for x, y in train_loader:
                x, y = x.to(device), y.to(device)
                optimizer.zero_grad(set_to_none=True)
                loss_fn(model(x), y).backward()
                optimizer.step()

            if epoch % log_every == 0 or epoch == cfg.epochs:
                train_mse = evaluate(model, train_loader, device)
                val_mse = evaluate(model, val_loader, device)

                print(f"epoch {epoch:4d}/{cfg.epochs}  train_mse={train_mse:.6f}  val_mse={val_mse:.6f}")

                if tracker is not None and run_id is not None:
                    try:
                        for name, value in [("train/mse", train_mse), ("val/mse", val_mse)]:
                            tracker.log_metrics(run_id=run_id, metric_name=name, metric_value=value, step=epoch)
                    except Exception:
                        pass

                metrics = {"train_mse": train_mse, "val_mse": val_mse}
        status = "FINISHED"
    finally:
        if tracker is not None and run_id is not None:
            try:
                tracker.finish_run(run_id=run_id, status=status)
            except Exception:
                pass

    return metrics


if __name__ == "__main__":
    results = run_function_approx_experiment(FuncApproxConfig())
    print(f"function_approx_experiment_complete train_mse={results['train_mse']:.6f}  val_mse={results['val_mse']:.6f}")
