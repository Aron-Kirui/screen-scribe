"""Entry point for the packaged app (pyside6-deploy / Nuitka).

The file name becomes the executable and .app name, so it is not __main__.py.
Build (run from this packaging/ folder):
    uv run pyside6-deploy -c pysidedeploy.spec --no-install -f
"""

from screen_scribe import main

main()
