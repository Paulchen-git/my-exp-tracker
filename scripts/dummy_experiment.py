from __future__ import annotations

import os
import time
from dataclasses import dataclass

import torch
from torch import nn

from my_exp_tracker import ExperimentTracker

TRACKER_URL = os.environ.get("TRACKER_URL", "http://localhost:8500")
RUN_ID = os.environ.get("RUN_ID")
CONFIG = os.environ.get("CONFIG")


@dataclass
class DummyConfig:
    input_dim: int = 8
    hidden_dim: int = 16
    output_dim: int = 1
    batch_size: int = 4
    steps: int = 1000
    lr: float = 1e-2
    seed: int = 7

    @classmethod
    def from_config(cls, config) -> DummyConfig:
        """Load config from a env variable that stores YAML."""
        if not config:
            print("No CONFIG environment variable found, using defaults")
            return cls()
        
        try:
            import yaml
        except ImportError:
            print("PyYAML not installed, cannot parse CONFIG, using defaults")
            return cls()
        
        try:
            config_dict = yaml.safe_load(config)
            return cls(**config_dict)
        except Exception as e:
            print(f"Error parsing CONFIG: {e}, using defaults")
            return cls()


class DummyModel(nn.Module):
    def __init__(self, input_dim: int, hidden_dim: int, output_dim: int) -> None:
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(input_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, output_dim),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)


def make_batch(cfg: DummyConfig) -> tuple[torch.Tensor, torch.Tensor]:
    x = torch.randn(cfg.batch_size, cfg.input_dim)
    y = x.sum(dim=-1, keepdim=True) * 0.1
    return x, y


def run_dummy_experiment(cfg: DummyConfig, tracker: ExperimentTracker | None) -> float:
    print(f"Starting dummy experiment with config: {cfg}")
    
    torch.manual_seed(cfg.seed)

    model = DummyModel(cfg.input_dim, cfg.hidden_dim, cfg.output_dim)
    optimizer = torch.optim.SGD(model.parameters(), lr=cfg.lr)
    loss_fn = nn.MSELoss()

    last_loss = 0.0
    model.train()
    try:
        for step in range(1, cfg.steps + 1):
            time.sleep(0.02)  # simulate some work
            x, y = make_batch(cfg)

            optimizer.zero_grad(set_to_none=True)
            pred = model(x)
            loss = loss_fn(pred, y)
            loss.backward()
            optimizer.step()

            last_loss = float(loss.detach().cpu().item())

            if tracker is not None:
                try:
                    tracker.log_metrics(
                        metric_name="train/loss",
                        metric_value=last_loss,
                        step=step,
                    )
                    # Log every 100 steps to avoid too much noise
                    if step % 100 == 0:
                        print(f"Step {step}: loss={last_loss:.6f}")
                except Exception as e:
                    print(f"Warning: Failed to log metrics: {e}")
    except KeyboardInterrupt:
        print("Experiment interrupted by user.")

    return last_loss


if __name__ == "__main__":
    if not RUN_ID:
        print("Error: RUN_ID environment variable not set")
        exit(1)
    
    cfg = DummyConfig.from_config(CONFIG)

    tracker = None
    try:
        tracker = ExperimentTracker(TRACKER_URL, run_id=int(RUN_ID))
    except Exception as e:
        print(f"Failed to initialize tracker: {e}")

    final_loss = run_dummy_experiment(cfg, tracker)
    print(f"dummy_experiment_complete final_loss={final_loss:.6f}")