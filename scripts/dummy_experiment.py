"""Dummy Experiment: Example neural network training with experiment tracking.

This script demonstrates how to use the my-exp-tracker SDK to log metrics
during a training loop. It trains a simple neural network on synthetic data
and logs training metrics to the experiment tracker.

Features:
- Simple 2-layer neural network
- Synthetic data generation
- Training and validation metrics
- Configurable hyperparameters via environment variables
- Optional experiment tracking integration
- Graceful error handling and logging

Usage:
    # With tracker enabled
    export TRACKER_URL=http://localhost:8500
    export RUN_ID=1
    python scripts/dummy_experiment.py

    # With custom configuration
    export CONFIG="lr=0.01,batch_size=32,steps=500"
    python scripts/dummy_experiment.py

    # Without tracker (local testing)
    python scripts/dummy_experiment.py

    # With configuration file
    export CONFIG="input_dim=10,hidden_dim=32,output_dim=2"
    python scripts/dummy_experiment.py

Environment Variables:
    TRACKER_URL: URL of the experiment tracker API (default: http://localhost:8500)
    RUN_ID: Run ID for the experiment tracker (optional)
    CONFIG: Hyperparameter configuration as comma-separated key=value pairs (optional)
"""

from __future__ import annotations

import logging
import os
import sys
import time
from dataclasses import dataclass
from typing import Optional

try:
    import torch
    from torch import nn
except ImportError:
    print("ERROR: PyTorch is not installed.")
    print("Please install it with: pip install torch")
    sys.exit(1)

try:
    from my_exp_tracker import ExperimentTracker
except ImportError:
    print("ERROR: my-exp-tracker is not installed.")
    print("Please install it with: pip install -e .")
    sys.exit(1)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

# Environment configuration
TRACKER_URL = os.environ.get("TRACKER_URL", "http://localhost:8500")
RUN_ID = os.environ.get("RUN_ID")
CONFIG_STR = os.environ.get("CONFIG")


@dataclass
class ExperimentConfig:
    """Configuration for the neural network experiment.

    Attributes:
        input_dim: Input feature dimension.
        hidden_dim: Hidden layer dimension.
        output_dim: Output dimension.
        batch_size: Training batch size.
        steps: Total number of training steps.
        lr: Learning rate.
        seed: Random seed for reproducibility.
        val_frequency: Evaluate validation metrics every N steps.
    """

    input_dim: int = 8
    hidden_dim: int = 16
    output_dim: int = 1
    batch_size: int = 4
    steps: int = 1000
    lr: float = 1e-2
    seed: int = 7
    val_frequency: int = 100

    @classmethod
    def from_env(cls, config_str: Optional[str]) -> ExperimentConfig:
        """Create config from environment variable string.

        Supports comma-separated key=value format:
            lr=0.01,batch_size=32,steps=500

        Args:
            config_str: Configuration string or None.

        Returns:
            ExperimentConfig instance with values from config_str or defaults.
        """
        if not config_str:
            logger.info("No CONFIG found, using default configuration")
            return cls()

        # Try YAML format first
        try:
            import yaml
            config_dict = yaml.safe_load(config_str)
            if isinstance(config_dict, dict):
                logger.info(f"Loaded config from YAML: {config_dict}")
                return cls(**config_dict)
        except ImportError:
            pass
        except Exception as e:
            logger.warning(f"Failed to parse as YAML: {e}")

        # Fall back to key=value format
        try:
            config_dict = {}
            for pair in config_str.split(","):
                key, value = pair.split("=")
                key = key.strip()
                value = value.strip()

                # Parse value as number or string
                try:
                    if "." in value:
                        config_dict[key] = float(value)
                    else:
                        config_dict[key] = int(value)
                except ValueError:
                    config_dict[key] = value

            logger.info(f"Loaded config from string: {config_dict}")
            return cls(**config_dict)
        except Exception as e:
            logger.error(f"Failed to parse CONFIG: {e}")
            logger.info("Using default configuration")
            return cls()


class SimpleNeuralNetwork(nn.Module):
    """Simple feedforward neural network with one hidden layer.

    Architecture:
        Linear(input_dim) -> ReLU -> Linear(output_dim)

    Args:
        input_dim: Number of input features.
        hidden_dim: Number of hidden units.
        output_dim: Number of output units.
    """

    def __init__(
        self,
        input_dim: int,
        hidden_dim: int,
        output_dim: int,
    ) -> None:
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(input_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, output_dim),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Forward pass through the network.

        Args:
            x: Input tensor of shape (batch_size, input_dim).

        Returns:
            Output tensor of shape (batch_size, output_dim).
        """
        return self.net(x)


def generate_synthetic_batch(
    batch_size: int,
    input_dim: int,
) -> tuple[torch.Tensor, torch.Tensor]:
    """Generate a batch of synthetic training data.

    Creates random input features and synthetic targets where
    target = 0.1 * sum(input_features).

    Args:
        batch_size: Number of samples.
        input_dim: Number of input features.

    Returns:
        Tuple of (features, targets) tensors.
    """
    features = torch.randn(batch_size, input_dim)
    targets = features.sum(dim=-1, keepdim=True) * 0.1
    return features, targets


def train_experiment(
    config: ExperimentConfig,
    tracker: Optional[ExperimentTracker] = None,
) -> dict:
    """Run the training experiment.

    Trains a neural network on synthetic data and optionally logs metrics
    to the experiment tracker.

    Args:
        config: Experiment configuration.
        tracker: Optional ExperimentTracker for remote logging.

    Returns:
        Dictionary with final experiment results.

    Raises:
        RuntimeError: If training encounters an unrecoverable error.
    """
    logger.info(f"Starting experiment with config:\n{config}")

    # Set random seed for reproducibility
    torch.manual_seed(config.seed)

    # Initialize model, optimizer, and loss
    model = SimpleNeuralNetwork(
        config.input_dim,
        config.hidden_dim,
        config.output_dim,
    )
    optimizer = torch.optim.SGD(model.parameters(), lr=config.lr)
    loss_fn = nn.MSELoss()

    # Metrics tracking
    model.train()
    best_val_loss = float("inf")
    final_train_loss = 0.0
    final_val_loss = 0.0

    logger.info(f"Starting training loop for {config.steps} steps...")

    try:
        for step in range(1, config.steps + 1):
            # Simulate work with small delay
            time.sleep(0.02)

            # Training step
            x_train, y_train = generate_synthetic_batch(
                config.batch_size,
                config.input_dim,
            )

            optimizer.zero_grad(set_to_none=True)
            pred_train = model(x_train)
            train_loss = loss_fn(pred_train, y_train)
            train_loss.backward()
            optimizer.step()

            final_train_loss = float(train_loss.detach().cpu().item())

            # Validation step and logging
            if step % config.val_frequency == 0:
                with torch.no_grad():
                    x_val, y_val = generate_synthetic_batch(
                        config.batch_size,
                        config.input_dim,
                    )
                    pred_val = model(x_val)
                    val_loss = loss_fn(pred_val, y_val)
                    final_val_loss = float(val_loss.detach().cpu().item())

                # Update best validation loss
                if final_val_loss < best_val_loss:
                    best_val_loss = final_val_loss
                    logger.info("New best validation loss!")

                # Log to tracker if available
                if tracker is not None:
                    try:
                        tracker.log_metrics(
                            metric_name="train/loss",
                            metric_value=final_train_loss,
                            step=step,
                        )
                        tracker.log_metrics(
                            metric_name="val/loss",
                            metric_value=final_val_loss,
                            step=step,
                        )
                    except Exception as e:
                        logger.warning(f"Failed to log metrics: {e}")

                logger.info(
                    f"Step {step}/{config.steps} - "
                    f"train_loss={final_train_loss:.6f}, "
                    f"val_loss={final_val_loss:.6f}"
                )

    except KeyboardInterrupt:
        logger.info("Training interrupted by user.")
    except Exception as e:
        logger.error(f"Training failed: {e}", exc_info=True)
        raise RuntimeError(f"Training failed: {e}") from e

    logger.info("Training completed successfully.")

    return {
        "final_train_loss": final_train_loss,
        "final_val_loss": final_val_loss,
        "best_val_loss": best_val_loss,
        "total_steps": config.steps,
    }


def main() -> None:
    """Main entry point for the experiment script."""
    logger.info("=" * 80)
    logger.info("Dummy Experiment: Neural Network Training with Experiment Tracking")
    logger.info("=" * 80)

    # Load configuration
    config = ExperimentConfig.from_env(CONFIG_STR)

    # Initialize tracker if RUN_ID is provided
    tracker = None
    if RUN_ID:
        try:
            tracker = ExperimentTracker(TRACKER_URL, run_id=int(RUN_ID))
            logger.info(
                f"✓ Tracker initialized: {TRACKER_URL} (run_id={RUN_ID})"
            )
        except Exception as e:
            logger.warning(f"Failed to initialize tracker: {e}")
            logger.info("Continuing without experiment tracking...")
    else:
        logger.info(
            "No RUN_ID provided. To enable tracking, set: export RUN_ID=<run_id>"
        )

    # Run the experiment
    try:
        results = train_experiment(config, tracker)

        # Log final results
        logger.info("=" * 80)
        logger.info("Final Results:")
        for key, value in results.items():
            logger.info(f"  {key}: {value}")
        logger.info("=" * 80)

    except Exception as e:
        logger.error(f"Experiment failed: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()