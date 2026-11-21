"""支持 ``python -m httpoke`` 直接运行。"""

import sys

from httpoke.cli import main

if __name__ == "__main__":
    sys.exit(main())
