import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# tests never talk to a real Redis / Langfuse / backend
os.environ["REDIS_URL"] = "redis://127.0.0.1:1/0"
os.environ["TRACING"] = "off"
os.environ.pop("BACKEND_URL", None)
