"""
Package entry point — allows `python __main__.py` or `python -m trading_bot`.
"""

import sys
import os

# Ensure the project root is on sys.path so `bot` and `cli` can be imported
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cli import app

if __name__ == "__main__":
    app()
