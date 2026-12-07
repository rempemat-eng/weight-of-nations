#!/usr/bin/env python3
"""Runs the browser tests against a local copy of the atlas.

    python3 tests/run.py                  every test
    python3 tests/run.py globe estimates  only the named ones (file names without 'test_' and '.py')

Needs:  pip install playwright ephem  &&  python3 -m playwright install chromium
The page loads d3 and its fonts from the internet, so a connection is needed. Each test opens the atlas in a
headless browser on a desktop and a phone-sized screen, clicks through it, and compares what is on screen with
figures worked out independently from the data files. A test fails if it lists any issue or the browser logs an error.
Screenshots are saved in tests/shots/.
"""
import functools                                                  # standard library: partial() pre-fills arguments of a function
import http.server                                                # standard library: a small web server for static files
import os                                                         # standard library: environment variables
import subprocess                                                 # standard library: run() starts another program and waits for it
import sys                                                        # standard library: command-line arguments, the Python in use, the exit code
import threading                                                  # standard library: run the web server alongside the tests
import time                                                       # standard library: measure how long each test takes
from pathlib import Path                                          # standard library: file paths as objects

HERE = Path(__file__).resolve().parent                            # the tests/ folder
ROOT = HERE.parent                                                # the repository folder, which is also the web site


class Quiet(http.server.SimpleHTTPRequestHandler):                # defined here: the standard file handler, minus its log lines
    def log_message(self, *args):                                 # called by the server for every request
        pass                                                      # print nothing, so the test output stays readable


def main():                                                       # defined here: serve the site, run the tests, report
    wanted = sys.argv[1:]                                         # test names given on the command line, if any
    tests = sorted(HERE.glob("test_*.py"))                        # Path.glob finds the test files; sorted gives a stable order
    if wanted:                                                    # keep only the ones asked for
        tests = [t for t in tests if t.stem[5:] in wanted]        # t.stem is the file name without .py; [5:] drops 'test_'
    handler = functools.partial(Quiet, directory=str(ROOT))       # a handler class that serves the repository folder
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)  # port 0 asks the system for any free port
    threading.Thread(target=server.serve_forever, daemon=True).start()   # serve in the background; daemon threads end with the program
    env = dict(os.environ, ATLAS_URL=f"http://127.0.0.1:{server.server_port}/index.html")  # tell the tests where the page is
    failed = []                                                   # names of the tests that did not pass
    for test in tests:                                            # one at a time: each drives its own browser
        began = time.time()                                       # seconds since 1970, to time the test
        done = subprocess.run([sys.executable, str(test)], env=env, cwd=HERE, capture_output=True, text=True)  # run it and keep its output
        ok = done.returncode == 0                                 # each test exits with 1 when it found issues
        print(f"{'pass' if ok else 'FAIL'}  {test.stem[5:]:14} {time.time() - began:5.0f}s") # one line per test: verdict, name, seconds
        if not ok:                                                # show what went wrong
            failed.append(test.stem[5:])                          # remember the name
            print(done.stdout[-3000:], done.stderr[-2000:])       # the end of its output holds the list of issues
    server.shutdown()                                             # stop the background server
    sys.exit(f"FAILED: {', '.join(failed)}" if failed else 0)     # a message and exit code 1, or a clean exit


if __name__ == "__main__":                                        # only when run as a script, not when imported
    main()                                                        # do the work
