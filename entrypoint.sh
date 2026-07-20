#!/bin/sh
set -e

# This script runs as root to prepare the environment before handing off to the application user.

# The main user for the application, should match the one in the Dockerfile.
APP_USER="appuser"

# Ensure the application directory and files are owned by the application user.
# This is crucial because Docker may auto-create the host directory as 'root',
# and SQLite database writes require write permissions on the parent directory to create WAL/temp files.
echo "Ensuring ownership of application files..."
chown ${APP_USER}:${APP_USER} /app
chown -R ${APP_USER}:${APP_USER} /app/config
chown -R ${APP_USER}:${APP_USER} /app/.codebuddy_creds
chown -R ${APP_USER}:${APP_USER} /app/accounts || true
chown -R ${APP_USER}:${APP_USER} /app/logs || true
chown ${APP_USER}:${APP_USER} /app/one-api.db || true
chown ${APP_USER}:${APP_USER} /app/one-api.db-wal || true
chown ${APP_USER}:${APP_USER} /app/one-api.db-shm || true
chown ${APP_USER}:${APP_USER} /app/db.sqlite || true
chown ${APP_USER}:${APP_USER} /app/db.sqlite-wal || true
chown ${APP_USER}:${APP_USER} /app/db.sqlite-shm || true
echo "Ownership fixed."

# Hand over control to the 'appuser' and execute the CMD from the Dockerfile.
# 'gosu' is a lightweight tool that does this without the weirdness of 'su' or 'sudo'.
# 'exec' is important because it replaces this script process with the main application,
# ensuring that signals (like CTRL+C) are correctly received by the application.
echo "Executing command as user ${APP_USER}: $@"
exec gosu ${APP_USER} "$@"
