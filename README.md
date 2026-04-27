# MyExpTracker

An open-source experiment tracking system for organizing machine learning experiments, visualizing results in real-time, and collaborating with your team.

**MyExpTracker** provides a simple Python client library (`ExperimentTracker`) that integrates into your training scripts, a REST API for data management, and a beautiful web dashboard for monitoring experiments across projects.

## Features

- **Simple Python API**: Initialize a tracker, log metrics and models with just a few lines of code
- **Real-time Dashboard**: Monitor experiments live with interactive metric visualization
- **Project Organization**: Group related experiments into projects for better organization
- **Model Artifact Storage**: Automatically save and retrieve model checkpoints for each run
- **REST API**: Full HTTP API for programmatic access to all data
- **Docker Support**: Out-of-the-box Docker Compose setup for deployment
- **Code Quality**: Built with ruff, pytest, and pre-commit hooks for consistency

## Quick Start

Get MyExpTracker running in under 2 minutes with Docker:

```bash
# Clone the repository
git clone <repo-url>
cd myexp_tracker

# Start all services (database, API, dashboard)
docker-compose up

# In another terminal, run an example experiment
TRACKER_URL=http://localhost:8500 python scripts/dummy_experiment.py
```

Then visit **http://localhost:8080** to see the dashboard.

## System Architecture

MyExpTracker consists of three main services:

```
┌─────────────────────────────────────────────────┐
│  Web Dashboard (http://localhost:8080)          │
│  - Real-time metric visualization              │
│  - Project & experiment management              │
│  - Theme switching (dark/light)                 │
└────────────────┬────────────────────────────────┘
                 │ HTTP
┌────────────────▼────────────────────────────────┐
│  REST API (http://localhost:8500)              │
│  - Project CRUD                                 │
│  - Run management                               │
│  - Metric logging                               │
│  - Model storage                                │
└────────────────┬────────────────────────────────┘
                 │ SQL
┌────────────────▼────────────────────────────────┐
│  PostgreSQL + TimescaleDB (localhost:5432)     │
│  - Efficient time-series metrics storage        │
│  - Project & run metadata                       │
│  - Model artifacts                              │
└─────────────────────────────────────────────────┘
```

## Prerequisites

### For Docker Deployment
- **Docker** (v20.10+)
- **Docker Compose** (v2.0+)

### For Local Development
- **Python** 3.10 or higher
- **PostgreSQL** 18 (if not using Docker) with **TimescaleDB** extension
- **uv** package manager (install via `pip install uv`)

## Installation & Setup

### Option 1: Docker Compose (Recommended)

This is the easiest way to get started. All services (database, API, dashboard) run in isolated containers.

```bash
# Clone the repository
git clone <repo-url>
cd myexp_tracker

# Build and start all services in the background
docker-compose up -d

# Wait for services to be ready (check health)
docker-compose ps

# View logs
docker-compose logs -f
```

The services will be available at:
- **Dashboard UI**: http://localhost:8080
- **API Server**: http://localhost:8500
- **Database**: localhost:5432 (PostgreSQL)

To stop the services:

```bash
docker-compose down
```

To remove all data and start fresh:

```bash
docker-compose down -v
```

### Option 2: Local Development Setup

If you want to run the application locally without Docker (useful for development):

#### Step 1: Install Python Dependencies

```bash
# Install uv (fast Python package manager)
pip install uv

# Create and activate virtual environment, install dependencies
uv sync

# Install pre-commit hooks for code quality checks
pre-commit install
```

#### Step 2: Set Up PostgreSQL Database

```bash
# Install PostgreSQL 18 and TimescaleDB extension
# On macOS with Homebrew:
brew install postgresql timescaledb-bundle

# Start PostgreSQL
brew services start postgresql

# Create database and enable TimescaleDB
createdb myexp_tracker_db
psql myexp_tracker_db -c "CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;"

# Initialize schema
psql myexp_tracker_db < src/myexp_tracker/database/init.sql
```

#### Step 3: Start API and Dashboard Services

```bash
# Terminal 1: Start the API server
POSTGRES_HOST=localhost POSTGRES_DB=myexp_tracker_db POSTGRES_USER=<your-user> \
POSTGRES_PASSWORD=<your-password> python src/myexp_tracker/api/app.py

# Terminal 2: Start the dashboard
POSTGRES_HOST=localhost POSTGRES_DB=myexp_tracker_db POSTGRES_USER=<your-user> \
POSTGRES_PASSWORD=<your-password> python src/myexp_tracker/dashboard/app.py

# Terminal 3: Run an experiment
TRACKER_URL=http://localhost:8500 python scripts/dummy_experiment.py
```

## Project Structure

```
myexp_tracker/
├── README.md                          # This file
├── pyproject.toml                     # Project metadata & dependencies
├── requirements.txt                   # Pinned dependencies (auto-generated)
├── conftest.py                        # Pytest configuration
├── docker-compose.yml                 # Multi-service orchestration
│
├── src/myexp_tracker/                 # Main package
│   ├── __init__.py                    # Exports ExperimentTracker
│   ├── tracker/
│   │   └── tracker.py                 # Client library for logging experiments
│   ├── api/
│   │   ├── app.py                     # REST API server (Flask)
│   │   ├── Dockerfile                 # API container definition
│   │   └── requirements.txt           # API dependencies
│   ├── dashboard/
│   │   ├── app.py                     # Dashboard backend (Flask)
│   │   ├── Dockerfile                 # Dashboard container definition
│   │   ├── requirements.txt           # Dashboard dependencies
│   │   ├── templates/
│   │   │   └── index.html             # Single-page app template
│   │   └── static/
│   │       ├── app.js                 # Client-side logic (polling, charting)
│   │       └── style.css              # Styling (dark/light themes)
│   ├── database/
│   │   └── init.sql                   # Database schema & hypertable setup
│   └── docker-compose.yml             # Service definitions
│
├── scripts/                           # Example experiments
│   ├── dummy_experiment.py            # Fast integration test (10 steps)
│   ├── function_approx_experiment.py  # MLP training with train/val split
│   └── mnist_experiment.py            # Full MNIST classification
│
├── tests/
│   ├── consistency/
│   │   ├── test_docstrings.py         # NumPy-style docstring validation
│   │   └── __init__.py
│   └── utils/
│       ├── check_docstrings.py        # Docstring inspection utilities
│       └── __init__.py
│
├── .github/
│   └── workflows/
│       ├── ci.yml                     # GitHub Actions: pytest + ruff
│       └── pre-commit.yml             # Pre-commit hook runner
│
└── .pre-commit-config.yaml            # Local code quality checks
```

## Development Workflow

### Code Quality with Ruff

All code must pass ruff linting and formatting:

```bash
# Check for linting issues
ruff check src/myexp_tracker

# Automatically fix formatting issues
ruff format src/myexp_tracker

# Check code style issues
ruff check --select E,W,F src/myexp_tracker
```

These checks run automatically on every `git commit` via pre-commit hooks.

### Running Tests

```bash
# Run all unit and integration tests
pytest tests/

# Run docstring tests (verify examples in docstrings work)
pytest --doctest-modules src/myexp_tracker

# Run consistency tests (NumPy-style docstrings)
pytest tests/consistency/test_docstrings.py --base_folder src/myexp_tracker

# Run specific test file
pytest tests/test_example.py -v

# Run with coverage report
pytest tests/ --cov=src/myexp_tracker
```

### Git Workflow with Pre-commit Hooks

Pre-commit hooks automatically check code quality before each commit:

```bash
# First-time setup: install the hooks
pre-commit install

# Hooks will now run automatically on `git commit`
# To manually run hooks on all files:
pre-commit run --all-files

# To skip hooks for emergency fixes (not recommended):
git commit --no-verify
```

## Using the ExperimentTracker API

### Basic Usage in Your Training Script

```python
from myexp_tracker import ExperimentTracker
import os

# Initialize tracker (points to API server)
tracker_url = os.environ.get("TRACKER_URL", "http://localhost:8500")
tracker = ExperimentTracker(tracker_url)

# Define your experiment configuration
config = {
    "learning_rate": 1e-3,
    "batch_size": 32,
    "epochs": 100,
    "optimizer": "Adam",
}

# Create a run (blocks until run ID is available)
run = tracker.log_run(
    config=config,
    name="experiment_1",
    project_name="my_project"
)
run_id = run["id"]

# Training loop: log metrics at each step
for epoch in range(100):
    # ... your training code ...
    train_loss = compute_loss(model, train_data)
    val_loss = compute_loss(model, val_data)
    
    # Log metrics (async - returns immediately, buffered write)
    tracker.log_metrics(
        run_id=run_id,
        metric_name="train/loss",
        metric_value=train_loss,
        step=epoch
    )
    tracker.log_metrics(
        run_id=run_id,
        metric_name="val/loss",
        metric_value=val_loss,
        step=epoch
    )

# Save your model checkpoint
tracker.log_model(
    model=model,
    run_id=run_id,
    model_type="pytorch"
)

# Mark run as complete (flushes all queued metrics)
tracker.finish_run(run_id=run_id, status="FINISHED")
```

### API Reference

#### `ExperimentTracker(tracker_url)`

Initialize a connection to the tracking server.

**Parameters:**
- `tracker_url` (str): URL of the API server (default: `http://localhost:8500`)

#### `tracker.log_run(config, name, project_name=None)`

Create a new run to track an experiment.

**Parameters:**
- `config` (dict): Configuration parameters to save with the run
- `name` (str): Human-readable name for this run
- `project_name` (str, optional): Project to organize this run under

**Returns:** Dict with `id` (run_id for subsequent calls)

#### `tracker.log_metrics(run_id, metric_name, metric_value, step)`

Log a metric value (queued asynchronously).

**Parameters:**
- `run_id` (str): ID returned from `log_run()`
- `metric_name` (str): Name of the metric (e.g., `train/loss`)
- `metric_value` (float): Value to log
- `step` (int): Training step or epoch number

#### `tracker.log_model(model, run_id, model_type)`

Save a model checkpoint.

**Parameters:**
- `model`: Model object (pickled and stored)
- `run_id` (str): ID returned from `log_run()`
- `model_type` (str): Type of model (e.g., `pytorch`, `tensorflow`)

#### `tracker.finish_run(run_id, status)`

Mark a run as complete and flush all queued metrics.

**Parameters:**
- `run_id` (str): ID returned from `log_run()`
- `status` (str): Final status (`FINISHED`, `FAILED`, etc.)

## REST API Endpoints

If you prefer to use the HTTP API directly:

```bash
# Create a project
curl -X POST http://localhost:8500/projects \
  -H "Content-Type: application/json" \
  -d '{"name": "my_project", "description": "Test project"}'

# Create a run
curl -X POST http://localhost:8500/runs \
  -H "Content-Type: application/json" \
  -d '{"project_id": 1, "name": "run_1", "config": {"lr": 0.001}}'

# Log a metric
curl -X POST http://localhost:8500/metrics \
  -H "Content-Type: application/json" \
  -d '{"run_id": 1, "name": "loss", "value": 0.45, "step": 10}'

# Get all projects
curl http://localhost:8500/projects

# Get metrics for a run
curl http://localhost:8500/runs/1

# Health check
curl http://localhost:8500/health
```

## Web Dashboard

Access the dashboard at **http://localhost:8080** to:

1. **View Projects**: See all projects and their experiments
2. **Select Runs**: Choose experiments to inspect in detail
3. **Visualize Metrics**: Interactive charts showing metric trends over steps
4. **Toggle Theme**: Switch between dark and light modes (preference saved)
5. **Export Data**: View raw metric data

### Dashboard Features

- **Real-time Updates**: Metrics refresh every 100ms for active runs
- **Multi-run Comparison**: View multiple runs side-by-side
- **Responsive Design**: Works on desktop, tablet, and mobile
- **Performance**: Efficient pagination for large experiment datasets

## Example Scripts

The repository includes complete example experiments demonstrating MyExpTracker usage:

### 1. Dummy Experiment (Fast Integration Test)

```bash
TRACKER_URL=http://localhost:8500 python scripts/dummy_experiment.py
```

Trains a simple 2-layer neural network for 1000 steps in ~2 minutes. Good for testing your setup.

### 2. Function Approximation

```bash
TRACKER_URL=http://localhost:8500 python scripts/function_approx_experiment.py
```

Trains an MLP to approximate $ f(x) = x \sin(5\pi x) $ with train/validation split. Demonstrates:
- Multiple metrics per run
- Train/validation split
- Real training workflow

### 3. MNIST Classification

```bash
TRACKER_URL=http://localhost:8500 python scripts/mnist_experiment.py
```

Full MNIST dataset training with accuracy tracking. Demonstrates:
- Dataset integration
- Multi-epoch training
- Real-world use case

For each script, check the dashboard at http://localhost:8080 to see metrics updating in real-time.

## Troubleshooting

### Database Connection Failed

**Problem**: `psycopg2.OperationalError: could not connect to server`

**Solution**:
- Verify PostgreSQL is running: `pg_isready -h localhost`
- Check credentials in environment variables or docker-compose.yml
- Ensure database exists: `psql -l | grep myexp_tracker_db`

### Port Already in Use

**Problem**: `Address already in use` when starting services

**Solution**:
```bash
# Find process using port 8500 (API)
lsof -i :8500

# Find process using port 8080 (Dashboard)
lsof -i :8080

# Kill the process
kill -9 <PID>
```

### Docker Services Won't Start

**Problem**: `docker-compose up` fails or services crash

**Solution**:
```bash
# Check service logs
docker-compose logs <service-name>

# Example: check API logs
docker-compose logs myexp-tracker-api

# Rebuild images
docker-compose down
docker-compose build --no-cache
docker-compose up
```

### Metrics Not Appearing in Dashboard

**Problem**: Logged metrics don't show up

**Solution**:
1. Verify API is running: `curl http://localhost:8500/health`
2. Check tracker initialization: `TRACKER_URL=http://localhost:8500`
3. Ensure `finish_run()` was called (flushes buffered metrics)
4. Check API logs: `docker-compose logs myexp-tracker-api`

### Pre-commit Hooks Failing

**Problem**: Commits blocked by ruff or other checks

**Solution**:
```bash
# Automatically fix formatting issues
ruff format src/myexp_tracker

# Manually fix linting errors
ruff check src/myexp_tracker --fix

# Then re-commit
git add .
git commit -m "Fix code quality issues"
```

## Contributing

Contributions are welcome! Please follow these guidelines:

1. **Fork and branch**: Create a feature branch from `main`
2. **Install pre-commit**: `pre-commit install` before making changes
3. **Follow code standards**: All code must pass `ruff` and `pytest`
4. **Add tests**: Include tests for new features
5. **Write docstrings**: Use NumPy-style docstrings for all functions/classes
6. **Open a PR**: Submit a pull request with a clear description

### Development Commands

```bash
# Run all checks locally (same as CI)
pytest tests/
pytest --doctest-modules src/myexp_tracker
ruff check src/myexp_tracker
ruff format src/myexp_tracker
pre-commit run --all-files
```

## License

[Add your license here]

## Support

- **Issues**: Open an issue on GitHub for bugs and feature requests
- **Documentation**: See the docstrings in the code for detailed API docs
- **Examples**: Check `scripts/` for working examples