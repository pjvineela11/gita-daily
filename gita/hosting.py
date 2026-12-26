"""Give Instagram a public address for the video, using the repo's own 'media' branch.

The branch is replaced on every run, so the repository does not grow.
"""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


def publish_files(paths):
    repo, token = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"]
    with tempfile.TemporaryDirectory() as tmp:
        def git(*args):
            r = subprocess.run(["git", "-C", tmp, *args], capture_output=True, text=True)
            if r.returncode:
                raise RuntimeError(f"git {args[0]} failed: " + r.stderr.replace(token, "***")[-400:])
            return r.stdout.strip()
        for p in paths:
            shutil.copy(p, tmp)
        git("init", "-q", "-b", "media")
        git("add", ".")
        git("-c", "user.name=gita-daily-bot", "-c", "user.email=bot@users.noreply.github.com",
            "commit", "-qm", "Today's videos")
        git("push", "-qf", f"https://x-access-token:{token}@github.com/{repo}.git", "media")
        sha = git("rev-parse", "HEAD")
    return {str(p): [f"https://raw.githubusercontent.com/{repo}/{sha}/{Path(p).name}",
                     f"https://cdn.jsdelivr.net/gh/{repo}@{sha}/{Path(p).name}"] for p in paths}
