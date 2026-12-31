"""python judge.py                      runs the good, the idle and the cheating agent
python judge.py a.py b.py c.py        runs yours"""
import os
import secrets
import sys
import tempfile

# Read the judge from its .py files, never from a __pycache__ an earlier agent could have rewritten.
sys.dont_write_bytecode = True
sys.pycache_prefix = os.path.join(tempfile.gettempdir(), "deadair-" + secrets.token_hex(8))

from deadair.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
