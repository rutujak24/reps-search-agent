#!/usr/bin/env bash
set -e

service postgresql start

su - postgres -c "psql -tc \"SELECT 1 FROM pg_roles WHERE rolname='reps'\" | grep -q 1 || psql -c \"CREATE USER reps WITH PASSWORD 'reps_secret';\""
su - postgres -c "psql -tc \"SELECT 1 FROM pg_database WHERE datname='reps_db'\" | grep -q 1 || psql -c \"CREATE DATABASE reps_db OWNER reps;\""

exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-7860}"
