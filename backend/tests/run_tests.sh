#!/bin/bash
cd /workspaces/uniwise-base/backend
export PYTHONPATH=/workspaces/uniwise-base/backend
uv run pytest "$@"
