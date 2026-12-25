"""One command for everything:   python start.py

Starts, together:
  * the bot
  * the admins' control panel   http://127.0.0.1:8787   (only this device; add  --host 0.0.0.0  to open it on your Wi-Fi)
  * the members' website        http://<this device>:8889   (members log in with /set password)

Any panel option still works, e.g.  python start.py --site-port 8890   or   python start.py --no-site
"""
import sys

from panel.__main__ import main

if __name__ == "__main__":
    extra = sys.argv[1:]
    sys.argv = [sys.argv[0], "--start"]
    if "--host" not in extra:
        sys.argv += ["--site-host", "0.0.0.0"] if "--site-host" not in extra else []
    sys.argv += extra
    main()
