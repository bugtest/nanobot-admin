#!/bin/bash
#
# Nanobot Web Admin Startup Script
#
# Usage:
#   ./run_admin.sh          # Start on default port 5000
#   ./run_admin.sh 8080     # Start on custom port
#   DEBUG=true ./run_admin.sh  # Enable debug mode
#

PORT=${1:-5000}
DEBUG=${DEBUG:-false}

echo "Starting Nanobot Web Admin Interface..."
echo "Port: $PORT"
echo "Debug: $DEBUG"

# Change to project root
cd "$(dirname "$0")/../.." || exit 1

# Check if Flask is installed
if ! python -c "import flask" 2>/dev/null; then
    echo "Flask not installed. Installing..."
    pip install flask
fi

# Start the web admin
export PYTHONPATH="${PYTHONPATH}:$(pwd)"
export FLASK_APP=web.admin.app
export PORT="$PORT"
export DEBUG="$DEBUG"

python -m web.admin.app
