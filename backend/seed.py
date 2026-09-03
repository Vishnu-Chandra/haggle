"""
Convenience entrypoint for seeding database
Usage: python seed.py
"""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from scripts.seed import seed

if __name__ == "__main__":
    seed()
