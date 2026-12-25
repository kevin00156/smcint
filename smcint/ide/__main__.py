"""`python -m smcint.ide REQUEST.json RESULT.json`: one helper run."""
import sys

from smcint.ide.helper import main

sys.exit(main())
