# My Experiment Tracker

A lightweight, self-hosted experiment tracking system inspired by Weights & Biases (W&B). Built from scratch, this tool helps you log, visualize, and manage machine learning experiments with a simple API and intuitive CLI.

## Features

- 📊 **Metric Logging**: Log training metrics, validation scores, and custom metrics with step tracking
- 🎯 **Project Management**: Organize experiments into projects
- 🔄 **Run Tracking**: Track individual experiment runs with configurations
- 🖥️ **Web Dashboard**: Visualize experiments in a clean, modern interface
- 🐍 **Python Client**: Easy-to-use Python SDK for logging metrics
- 💻 **CLI Interface**: Command-line tool for managing projects and runs
- 🐳 **Docker Support**: One-command deployment with Docker Compose
- 📦 **PostgreSQL Backend**: TimescaleDB for efficient time-series data storage

## Architecture

```
┌─────────────────────────────────────────────────────┐
│                    User Machines                    │
│  ┌──────────────┐           ┌──────────────┐       │
│  │  Python CLI  │           │ Python Code  │       │
│  │   (experiments.py)       │  w/ Tracker  │       │
│  └──────┬───────┘           └──────┬───────┘       │
│         │                          │                │
└─────────┼──────────────────────────┼────────────────┘
          │   HTTP REST API         │
          │                         │
┌─────────▼─────────────────────────▼────────────────┐
│                   Tracker Host                     │
│                                                    │
│  ┌──────────────────────────────────────────┐    │
│  │  Dashboard (Port 8080)                   │    │
│  │  - Project management UI                 │    │
│  │  - Experiment visualization              │    │
│  │  - Metric charts                         │    │
│  └──────────────────────────────────────────┘    │
│                       │                           │
│  ┌────────────────────▼──────────────────────┐   │
│  │  API Server (Port 8500)                   │   │
│  │  - REST endpoints for projects/runs       │   │
│  │  - Metric ingestion                       │   │
│  │  - Data validation & business logic       │   │
│  └────────────────────┬──────────────────────┘   │
│                       │                           │
│  ┌────────────────────▼──────────────────────┐   │
│  │  PostgreSQL + TimescaleDB                 │   │
│  │  - Project metadata                       │   │
│  │  - Run configurations                     │   │
│  │  - Time-series metrics                    │   │
│  └──────────────────────────────────────────┘    │
│                                                    │
└────────────────────────────────────────────────────┘
```

---

## Quick Start

### For Users: Using an Already Deployed Tracker

If your tracking server is already deployed (e.g., running at `http://tracker.example.com:8080`), follow these steps to start logging experiments.

#### Installation

Clone the repository and install in development mode:

```bash
git clone https://github.com/yourusername/my-exp-tracker.git
cd my-exp-tracker
pip install -e .
```

This installs the `my-exp-tracker` package along with all dependencies, making the `track` CLI command available globally.

#### Using the Python Client

The easiest way to log metrics during an experiment is using the `ExperimentTracker` SDK:

```python
from my_exp_tracker import ExperimentTracker

# Initialize tracker
# Tip: Get RUN_ID from the web dashboard after creating a new run
tracker = ExperimentTracker(
    tracker_url="http://tracker.example.com:8500",
    run_id=123  # Your run ID
)

# Log metrics during training
for step in range(1000):
    loss = calculate_loss()  # Your loss calculation
    accuracy = calculate_accuracy()  # Your accuracy calculation
    
    tracker.log_metrics(
        metric_name="train/loss",
        metric_value=loss,
        step=step
    )
    tracker.log_metrics(
        metric_name="train/accuracy",
        metric_value=accuracy,
        step=step
    )
```

#### Using the CLI

Manage experiments from the command line:

```bash
# List all projects
track project list --tracker-url http://tracker.example.com:8500

# Create a new project
track project create \
  --tracker-url http://tracker.example.com:8500 \
  --name "My Cool Experiment" \
  --description "Testing new architecture"

# Create a new run in a project
track run create \
  --tracker-url http://tracker.example.com:8500 \
  --project-id 1 \
  --name "Run 1" \
  --config "lr=0.001,batch_size=64"

# List all runs in a project
track run list --tracker-url http://tracker.example.com:8500 --project-id 1
```

#### Setting Default Tracker URL

To avoid passing `--tracker-url` every time, set an environment variable:

```bash
export TRACKER_URL=http://tracker.example.com:8500

# Now you can omit the --tracker-url flag
track project list
```

#### Web Dashboard

Open your browser and navigate to your tracker URL:

```
http://tracker.example.com:8080
```

The dashboard provides:
- 📋 Project overview and management
- 📊 Real-time metric visualization
- 🗑️ Delete projects and manage runs
- 📈 Compare experiments across runs

---

## For Developers/Deployers: Setting Up Your Own Tracker

### Prerequisites

- **Docker** and **Docker Compose** (recommended)
- **Python 3.13+** (if deploying without Docker)
- **PostgreSQL 18+** with TimescaleDB (if not using Docker)

### Quick Deploy with Docker Compose

This is the easiest way to get started:

```bash
# Clone the repository
git clone https://github.com/yourusername/my-exp-tracker.git
cd my-exp-tracker

# Create environment configuration
cp .env.example .env

# Edit .env to set secure credentials for production
# nano .env

# Start all services
docker-compose -f src/my_exp_tracker/docker-compose.yml up -d

# Verify services are running
docker-compose -f src/my_exp_tracker/docker-compose.yml ps
```

The tracker will be available at:
- **Dashboard**: http://localhost:8080
- **API**: http://localhost:8500
- **Database**: localhost:5432

#### Environment Variables

Create a `.env` file in the root directory (copy from `.env.example`):

```bash
# Database credentials
POSTGRES_USER=postgres
POSTGRES_PASSWORD=your_secure_password_here  # CHANGE THIS!
POSTGRES_DB=myexp_tracker_db
POSTGRES_HOST=myexp-tracker-db
POSTGRES_PORT=5432

# API Configuration
API_HOST=myexp-tracker-api
API_PORT=8500

# Dashboard Configuration
DASHBOARD_PORT=8080
```

⚠️ **Security**: In production, ensure you set strong credentials and restrict network access.

### Manual Deployment (Without Docker)

If you prefer to deploy without Docker:

#### 1. Set Up PostgreSQL with TimescaleDB

```bash
# On Ubuntu/Debian
sudo apt-get install postgresql postgresql-contrib
sudo -u postgres createdb myexp_tracker_db
sudo -u postgres psql myexp_tracker_db < src/my_exp_tracker/database/init.sql
```

#### 2. Install Python Dependencies

```bash
pip install -r requirements.txt
pip install -r requirements-dev.txt  # Optional: for development
```

#### 3. Set Environment Variables

```bash
export POSTGRES_USER=postgres
export POSTGRES_PASSWORD=your_password
export POSTGRES_DB=myexp_tracker_db
export POSTGRES_HOST=localhost
export POSTGRES_PORT=5432
```

#### 4. Run the API Server

```bash
cd src/my_exp_tracker
python -m flask --app api/app.py run --port 8500
```

#### 5. Run the Dashboard (in another terminal)

```bash
cd src/my_exp_tracker/dashboard
python -m flask --app app.py run --port 8080
```

### Production Deployment Checklist

- [ ] Set strong database credentials in `.env`
- [ ] Use a reverse proxy (nginx/Apache) with HTTPS
- [ ] Configure firewall rules to restrict access
- [ ] Set up regular database backups
- [ ] Monitor logs and set up alerts
- [ ] Use secrets management for sensitive data
- [ ] Enable PostgreSQL authentication (don't use default credentials)
- [ ] Consider using a managed database service (AWS RDS, Azure Database, etc.)

---

## Usage Examples

### Example 1: Training a Neural Network with Tracking

```python
import os
import torch
from torch import nn
from my_exp_tracker import ExperimentTracker

# Get configuration from environment
TRACKER_URL = os.environ.get("TRACKER_URL", "http://localhost:8500")
RUN_ID = int(os.environ.get("RUN_ID", "1"))

# Initialize tracker
tracker = ExperimentTracker(tracker_url=TRACKER_URL, run_id=RUN_ID)

# Your training loop
model = nn.Linear(10, 1)
optimizer = torch.optim.SGD(model.parameters(), lr=0.01)
loss_fn = nn.MSELoss()

for epoch in range(100):
    x = torch.randn(32, 10)
    y = torch.randn(32, 1)
    
    optimizer.zero_grad()
    pred = model(x)
    loss = loss_fn(pred, y)
    loss.backward()
    optimizer.step()
    
    # Log metrics to tracker
    tracker.log_metrics(
        metric_name="train/loss",
        metric_value=float(loss),
        step=epoch
    )
    
    print(f"Epoch {epoch}: Loss = {loss:.4f}")
```

### Example 2: Using Configuration Files

```bash
# Create a run with configuration
track run create \
  --tracker-url http://localhost:8500 \
  --project-id 1 \
  --name "Experiment with Config" \
  --config "lr=0.001,batch_size=32,optimizer=adam"
```

### Example 3: Batch Experiments

```bash
#!/bin/bash

# Run multiple experiments with different learning rates
for lr in 0.001 0.01 0.1; do
    echo "Starting experiment with lr=$lr"
    
    # Create a new run
    RUN_OUTPUT=$(track run create \
      --tracker-url http://localhost:8500 \
      --project-id 1 \
      --name "LR Sweep $lr" \
      --config "lr=$lr,batch_size=32")
    
    # Extract run ID and run your experiment
    RUN_ID=$(echo $RUN_OUTPUT | grep -o '"id": [0-9]*' | grep -o '[0-9]*')
    
    python train.py --lr $lr --run-id $RUN_ID
done
```

### Example 4: Logging Multiple Metrics

```python
from my_exp_tracker import ExperimentTracker

tracker = ExperimentTracker(tracker_url="http://localhost:8500", run_id=123)

# Log different types of metrics
metrics = {
    "train/loss": 0.45,
    "train/accuracy": 0.92,
    "val/loss": 0.48,
    "val/accuracy": 0.90,
    "learning_rate": 0.001,
    "gpu_memory_mb": 4096,
}

for metric_name, metric_value in metrics.items():
    tracker.log_metrics(
        metric_name=metric_name,
        metric_value=metric_value,
        step=epoch
    )
```

---

## API Reference

### Authentication

Currently, the API does not require authentication. In production, consider adding API keys or OAuth2.

### Endpoints

#### Projects

- **GET** `/projects` - List all projects
- **POST** `/projects` - Create a new project
- **GET** `/projects/<id>` - Get project details
- **DELETE** `/projects/<id>` - Delete a project

#### Runs

- **GET** `/runs` - List all runs (optionally filter by project_id)
- **POST** `/runs` - Create a new run
- **GET** `/runs/<id>` - Get run details
- **DELETE** `/runs/<id>` - Delete a run

#### Metrics

- **POST** `/metrics` - Log a metric
- **GET** `/metrics/<run_id>` - Get all metrics for a run

### Example API Requests

```bash
# Create a project
curl -X POST http://localhost:8500/projects \
  -H "Content-Type: application/json" \
  -d '{"name": "My Project", "description": "ML Experiments"}'

# Create a run
curl -X POST http://localhost:8500/runs \
  -H "Content-Type: application/json" \
  -d '{"project_id": 1, "name": "Run 1", "config": "lr=0.001"}'

# Log a metric
curl -X POST http://localhost:8500/metrics \
  -H "Content-Type: application/json" \
  -d '{"run_id": 1, "metric_name": "train/loss", "value": 0.45, "step": 100}'

# Get metrics for a run
curl http://localhost:8500/metrics/1
```

---

## Project Structure

```
my-exp-tracker/
├── README.md                        # This file
├── pyproject.toml                   # Project configuration
├── requirements.txt                 # Production dependencies
├── requirements-dev.txt             # Development dependencies
├── .env.example                     # Environment variable template
├── configs/
│   ├── run.yaml                     # Example run configuration
│   └── sweep.yaml                   # Example sweep configuration
├── scripts/
│   └── dummy_experiment.py          # Example training script
├── src/my_exp_tracker/
│   ├── __init__.py
│   ├── cli.py                       # CLI entry point
│   ├── docker-compose.yml           # Docker Compose configuration
│   ├── api/
│   │   ├── app.py                   # Flask API application
│   │   ├── Dockerfile               # API container configuration
│   │   ├── requirements.txt          # API dependencies
│   │   ├── db/
│   │   │   ├── __init__.py
│   │   │   └── connection.py        # Database connection pool
│   │   ├── services/
│   │   │   ├── projects.py          # Project business logic
│   │   │   ├── runs.py              # Run business logic
│   │   │   ├── metrics.py           # Metrics business logic
│   │   │   ├── errors.py            # Custom exceptions
│   │   │   └── constants.py         # Constants
│   │   └── validation/
│   │       ├── projects.py          # Project validation
│   │       ├── runs.py              # Run validation
│   │       └── metrics.py           # Metric validation
│   ├── dashboard/
│   │   ├── app.py                   # Flask dashboard application
│   │   ├── Dockerfile               # Dashboard container
│   │   ├── requirements.txt          # Dashboard dependencies
│   │   ├── api_client.py            # HTTP client for API
│   │   ├── static/
│   │   │   ├── app.js               # Dashboard JavaScript
│   │   │   └── style.css            # Dashboard styling
│   │   └── templates/
│   │       └── index.html           # Dashboard HTML
│   ├── database/
│   │   └── init.sql                 # Database schema initialization
│   ├── tracker/
│   │   └── tracker.py               # Python SDK
│   └── utils/
│       └── utils.py                 # Utility functions
```

---

## Development

### Setting Up Development Environment

```bash
# Clone the repository
git clone https://github.com/yourusername/my-exp-tracker.git
cd my-exp-tracker

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements-dev.txt
pip install -e .
```

### Running Tests

```bash
pytest tests/
```

### Code Style

The project uses:
- **Black** for code formatting
- **Ruff** for linting
- **MyPy** for type checking

```bash
# Format code
black src/ scripts/

# Lint code
ruff check src/ scripts/

# Type check
mypy src/
```

### Building Docker Images

```bash
# Build all images
docker-compose -f src/my_exp_tracker/docker-compose.yml build

# Build specific service
docker build -t myexp-tracker-api src/my_exp_tracker/api/
docker build -t myexp-tracker-dashboard src/my_exp_tracker/dashboard/
```

### Troubleshooting

#### Database Connection Issues

If you see `POSTGRES_PASSWORD` errors:
1. Ensure `.env` file exists with correct credentials
2. Verify database is running: `docker-compose ps`
3. Check logs: `docker-compose logs myexp-tracker-db`

#### API Connection Issues

Verify API is running:
```bash
curl http://localhost:8500/health
```

Should return: `{"status": "ok"}`

#### Dashboard Not Loading

1. Check if API is accessible from dashboard
2. Verify environment variables are set: `docker-compose config`
3. Check logs: `docker-compose logs myexp-tracker-dashboard`

---

## Security Considerations

### For Users

- Keep your `TRACKER_URL` private
- Don't log sensitive information in metrics
- Use HTTPS in production

### For Deployers

- **Change default credentials** before deploying
- Use environment variables for sensitive data
- Run behind a reverse proxy with HTTPS
- Implement authentication/authorization if needed
- Regularly backup your database
- Monitor and log API access
- Use strong database passwords
- Restrict database network access
- Keep dependencies updated

### Do NOT commit to version control

- `.env` files with actual credentials
- Database passwords
- API keys
- Any sensitive configuration

Use `.env.example` as a template instead.

---

## Performance Tips

- **Batch Metric Logging**: Log multiple metrics together to reduce HTTP requests
- **Use TimescaleDB Compression**: Enable compression for old metrics to save space
- **Database Indexing**: The schema includes indexes on commonly queried columns
- **Regular Backups**: Implement automated backups for production deployments
- **Monitor Disk Usage**: Time-series data can grow quickly; implement retention policies

---

## Contributing

Contributions are welcome! Please feel free to submit issues or pull requests.

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

---

## License

This project is licensed under the MIT License - see the LICENSE file for details.

---

## Support

For issues, questions, or suggestions:
- Open an issue on GitHub
- Check existing documentation
- Review example scripts in `/scripts/`

---

## Roadmap

- [ ] Authentication and authorization
- [ ] Run comparison and visualization
- [ ] Experiment grouping (sweeps)
- [ ] Webhook notifications
- [ ] Data export (CSV, JSON)
- [ ] Multi-tenant support
- [ ] Advanced filtering and search
- [ ] Metric aggregation and statistics
- [ ] Model versioning
- [ ] Performance benchmarks

---

## Acknowledgments

Inspired by [Weights & Biases](https://wandb.ai), built as a learning exercise and self-hosted alternative for ML experiment tracking.