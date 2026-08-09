#!/usr/bin/env bash
set -e
python -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
cp -n .env.example .env || true
echo "✅ Setup done. Fill .env, then run: python -m kai"
