import subprocess
import sys

# A command whose output is cut short by `| head`: many lines into a pipe closed early.
_SCRIPT = """
import job_finder, job_finder.cli

def many_lines(argv=None):
    for i in range(100_000):
        print(f"line {i}")
    return 0

job_finder.cli.main = many_lines
job_finder.main()
"""


def test_closed_pipe_exits_quietly():
    proc = subprocess.Popen(
        [sys.executable, "-c", _SCRIPT],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert proc.stdout is not None and proc.stderr is not None
    proc.stdout.readline()
    proc.stdout.close()  # what `head` does after its first lines
    err = proc.stderr.read().decode()
    proc.wait(timeout=30)
    assert "Traceback" not in err
    assert "BrokenPipeError" not in err
