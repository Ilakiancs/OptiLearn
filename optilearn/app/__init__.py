"""OptiLearn server package.

On macOS the faiss and torch wheels each bundle their own copy of the OpenMP runtime
(libomp.dylib). Using both in one process (a curriculum search and the embedding or
speech models) aborts Python with "OMP: Error #15". Allowing the duplicate is the
workaround both projects document; it has to be set before either library loads, so it
lives here, where every entry point (app.main, app.serve, desktop.py, scripts) passes.
Windows and Linux wheels do not bundle two copies, so nothing changes there.
"""
import os
import sys

if sys.platform == "darwin":
    os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
