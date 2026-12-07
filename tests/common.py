"""Shared settings for the browser tests: where the repository is, which page to open, where screenshots go."""
import os                                                         # standard library: environment variables and folders
from pathlib import Path                                          # standard library: file paths as objects

ROOT = str(Path(__file__).resolve().parent.parent) + "/"          # the repository folder, with a trailing slash so 'ROOT + "data/x.json"' works
URL = os.environ.get("ATLAS_URL", "http://127.0.0.1:8771/index.html")  # the page under test; tests/run.py sets this to its own local server
OUT = ROOT + "tests/shots/"                                       # screenshots land here (ignored by git) for looking at afterwards
os.makedirs(OUT, exist_ok=True)                                   # os.makedirs creates the folder; exist_ok avoids an error if it is there
