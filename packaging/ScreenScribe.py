"""Entry point for the packaged app (pyside6-deploy / Nuitka).

The file name becomes the executable and .app name, so it is not __main__.py.
Build: sh packaging/build.sh  (builds, then signs if the "Screen Scribe Dev" cert exists)
"""

from screen_scribe import main

main()
