#!/usr/bin/env python3
import os, sys, subprocess

repo_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
env = os.environ.copy()
env["SAVEGARAGE_NO_BROWSER"] = "1"
env["SAVEGARAGE_LIFELINE"] = "stdin"

proc = subprocess.Popen(
    [sys.executable, os.path.join(repo_dir, "engine", "main.py"), "--no-browser"],
    stdin=sys.stdin,
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
    env=env
)
proc.wait()
