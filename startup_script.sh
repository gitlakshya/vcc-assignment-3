#!/bin/bash
# GCP Instance Startup Script
# This script runs on each newly provisioned GCP instance

set -euo pipefail
exec > >(tee /var/log/startup.log) 2>&1

echo "=== Cloud Auto-Scale Instance Startup ==="
echo "Started at: $(date)"

# Update and install Docker
apt-get update -y
apt-get install -y docker.io curl wget

# Start Docker
systemctl start docker
systemctl enable docker

# Pull and run the Flask application
# Replace YOUR_REGISTRY with your Docker registry path
REGISTRY="gcr.io/YOUR_PROJECT_ID"
IMAGE="${REGISTRY}/flask-app:latest"

echo "Pulling image: ${IMAGE}"
docker pull "${IMAGE}"

echo "Starting application container..."
docker run -d \
  --name flask-app \
  --restart always \
  -p 5000:5000 \
  -e PORT=5000 \
  "${IMAGE}"

# Install Node Exporter for monitoring
NODE_VER="1.6.1"
wget -q "https://github.com/prometheus/node_exporter/releases/download/v${NODE_VER}/node_exporter-${NODE_VER}.linux-amd64.tar.gz"
tar xzf "node_exporter-${NODE_VER}.linux-amd64.tar.gz"
cp "node_exporter-${NODE_VER}.linux-amd64/node_exporter" /usr/local/bin/

# Run Node Exporter
nohup /usr/local/bin/node_exporter &

echo "=== Startup complete at $(date) ==="
echo "Flask app running on port 5000"
echo "Node Exporter running on port 9100"
