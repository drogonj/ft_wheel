#!/bin/sh
set -e

if [ -z "$POSTGRES_PASSWORD" ]; then
  echo "Error: POSTGRES_PASSWORD is not set. Please provide a valid password."
  exit 1
fi
if [ -z "$POSTGRES_DB" ]; then
  echo "Error: POSTGRES_DB is not set. Please provide a valid database name."
  exit 1
fi

exec docker-entrypoint.sh "$@"