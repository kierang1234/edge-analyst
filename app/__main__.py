"""Start the app: .venv/bin/python -m app [--port 8000] [--lan]"""
import argparse
import socket

import uvicorn

p = argparse.ArgumentParser()
p.add_argument("--port", type=int, default=8000)
p.add_argument("--lan", action="store_true", help="listen on your Wi-Fi so your phone can open it")
a = p.parse_args()
host = "0.0.0.0" if a.lan else "127.0.0.1"
if a.lan:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        print(f"\n  On your phone (same Wi-Fi): http://{s.getsockname()[0]}:{a.port}\n")
        s.close()
    except OSError:
        pass
print(f"  On this computer: http://localhost:{a.port}\n")
uvicorn.run("app.server:app", host=host, port=a.port, log_level="warning")
