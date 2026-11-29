#!/bin/sh
set -e

echo "Building and starting jellyfish-registry..."

# Generate encryption key if not set
if [ -z "$ENCRYPTION_KEY" ]; then
    python -c "
import base64
from cryptography.fernet import Fernet
key = Fernet.generate_key().decode()
with open('.env', 'a') as f:
    f.write(f'\nENCRYPTION_KEY={key}\n')
print(f'Generated encryption key')
"
fi

# Wait for database
echo "Waiting for database to be ready..."
until pg_isready -h db -p 5432 -U jellyfish; do
  sleep 1
done
echo "Database is ready"

# Run migrations
echo "Running migrations..."
alembic upgrade head

# Start server
echo "Starting registry server..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload