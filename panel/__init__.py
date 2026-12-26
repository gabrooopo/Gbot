"""Web control panel for the bot.

    python -m panel          start the panel (then open the address it prints in a browser)

panel/__main__.py  the panel web server (starts/stops the bot, console, password login)
panel/runner.py    runs main.py with the control API attached (the panel starts it for you)
panel/api.py       small local API inside the bot process (money, admins, messages ...)
panel/web/         the page you see in the browser
"""
