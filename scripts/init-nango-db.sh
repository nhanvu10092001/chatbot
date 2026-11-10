#!/bin/bash
set -e

# Automatically create the nango database if it does not exist
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    SELECT 'CREATE DATABASE nango' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'nango')\gexec
EOSQL
