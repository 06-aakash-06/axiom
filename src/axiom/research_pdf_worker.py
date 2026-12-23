"""Execute Poppler with a bounded output file and CPU allowance."""
import os
import resource
import sys

resource.setrlimit(resource.RLIMIT_FSIZE, (2_000_000, 2_000_000))
resource.setrlimit(resource.RLIMIT_CPU, (10, 10))
os.execvp('pdftotext', ['pdftotext', '-f', '1', '-l', '20', '-layout', sys.argv[1], sys.argv[2]])
