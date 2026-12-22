#!/bin/sh
set -e

echo "Applying database migrations..."
alembic upgrade heads

echo "Ensuring first admin..."
python cli.py create-admin

echo "Starting supervisor..."
exec supervisord -c /scripts/supervisord.conf
