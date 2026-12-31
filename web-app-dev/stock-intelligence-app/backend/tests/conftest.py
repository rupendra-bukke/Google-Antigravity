import os
import sys

# Run from backend/ (pytest) with the backend folder importable, no real services.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("AUTH_REQUIRED", "true")
