#!/usr/bin/env python
import os
import sys

# Change to backend directory
backend_dir = os.path.dirname(os.path.abspath(__file__))
os.chdir(backend_dir)

# Add backend dir to Python path
sys.path.insert(0, backend_dir)

# Set PYTHONPATH environment variable
os.environ['PYTHONPATH'] = backend_dir

# Import and run uvicorn directly
import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=False  # Disable reload due to multiprocessing issues
    )
