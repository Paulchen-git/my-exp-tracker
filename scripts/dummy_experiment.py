"""Dummy experiment used for integration testing.

This script intentionally keeps everything small and fast while exercising:
1) model construction,
2) a training loop,
3) metric/reporting via the ExperimentTracker.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass

import torch
from torch import nn

from myexp_tracker import ExperimentTracker

TRACKER_URL = os.environ.get("TRACKER_URL", "http://localhost:8500")
PROJECT_NAME = os.environ.get("PROJECT_NAME", "test_project")
SWEEP_NAME = os.environ.get("SWEEP_NAME")
RUN_ID_OUTPUT_FILE = os.environ.get("RUN_ID_OUTPUT_FILE")


@dataclass
class DummyConfig:
    input_dim: int = 8
    hidden_dim: int = 16
    output_dim: int = 1
    batch_size: int = 4
    steps: int = 1000
    lr: float = 1e-2
    seed: int = 7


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
    torch.manual_seed(cfg.seed)

    model = DummyModel(cfg.input_dim, cfg.hidden_dim, cfg.output_dim)
    optimizer = torch.optim.SGD(model.parameters(), lr=cfg.lr)
    loss_fn = nn.MSELoss()

    run_id = None

    if tracker is not None:
        try:
            run = tracker.log_run(config=cfg.__dict__, name="dummy_experiment")
            run_id = run.get("id")
            if RUN_ID_OUTPUT_FILE and run_id is not None:
                with open(RUN_ID_OUTPUT_FILE, "w", encoding="utf-8") as handle:
                    handle.write(str(run_id))
        except Exception:
            tracker = None

    last_loss = 0.0
    model.train()
    status = "FAILED"
    try:
        for step in range(1, cfg.steps + 1):
            time.sleep(0.1)  # simulate some work
            x, y = make_batch(cfg)

            optimizer.zero_grad(set_to_none=True)
            pred = model(x)
            loss = loss_fn(pred, y)
            loss.backward()
            optimizer.step()

            last_loss = float(loss.detach().cpu().item())

            if tracker is not None and run_id is not None:
                try:
                    tracker.log_metrics(
                        run_id=run_id,
                        metric_name="train/loss",
                        metric_value=last_loss,
                        step=step,
                    )
                except Exception:
                    pass
        status = "FINISHED"
    except KeyboardInterrupt:
        print("Experiment interrupted by user, marking as CANCELED.")
        status = "CANCELED"
        if tracker is not None and run_id is not None:
            try:
                tracker.finish_run(run_id=run_id, status=status)
            except Exception:
                pass
    finally:
        if tracker is not None and run_id is not None:
            try:
                tracker.finish_run(run_id=run_id, status=status)
            except Exception:
                pass

    return last_loss


if __name__ == "__main__":
    cfg = DummyConfig()
    config_json = os.environ.get("DUMMY_CONFIG_JSON")
    if config_json:
        parsed = json.loads(config_json)
        for key, value in parsed.items():
            if hasattr(cfg, key):
                setattr(cfg, key, value)

    tracker = ExperimentTracker(TRACKER_URL, project_name=PROJECT_NAME, sweep_name=SWEEP_NAME)

    final_loss = run_dummy_experiment(cfg, tracker)
    print(f"dummy_experiment_complete final_loss={final_loss:.6f}")
