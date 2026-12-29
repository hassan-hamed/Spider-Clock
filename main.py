#!/usr/bin/env python3
"""Entry point for the Spider Clock desktop application.

Run:
    pip install -r requirements.txt
    python main.py
    python main.py --theme cyber --time 09:07:07 --alarm 09:10
"""

from spider_clock.app import main

if __name__ == "__main__":
    raise SystemExit(main())
