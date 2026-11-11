import os
import sys


def main() -> None:
    from job_finder import cli

    try:
        code = cli.main()
        sys.stdout.flush()  # a closed pipe shows up here, not at interpreter exit
    except BrokenPipeError:
        # The reader went away (`job-finder ranked | head`): stop quietly. Point stdout at
        # devnull so Python's own flush at exit doesn't raise the same error again.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        raise SystemExit(1) from None
    raise SystemExit(code)
