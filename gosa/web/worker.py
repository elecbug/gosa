"""Run a single typesetting job with process-local limits in the Linux image."""

import sys

from gosa.__main__ import main


if __name__ == "__main__":
    if sys.platform.startswith("linux"):
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (40, 45))
        resource.setrlimit(resource.RLIMIT_AS, (1536 * 1024**2,) * 2)
        resource.setrlimit(resource.RLIMIT_FSIZE, (64 * 1024**2,) * 2)
    main()
