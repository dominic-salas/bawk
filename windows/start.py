"""What the packed program starts from. From the source it is `python -m bawk`."""

import sys

from bawk.__main__ import main

sys.exit(main())
