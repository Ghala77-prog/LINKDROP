import sys
import ctypes
import threading
import time
import urllib.request

import uvicorn
import webview

from main import app


def start_server():
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8765,
        log_level="warning",
    )


def wait_for_server():
    for _ in range(60):
        try:
            urllib.request.urlopen(
                "http://127.0.0.1:8765",
                timeout=1,
            )
            return True
        except Exception:
            time.sleep(0.2)
    return False



if __name__ == "__main__":
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
        "LINKDROP.Desktop.1"
    )

    threading.Thread(
        target=start_server,
        daemon=True,
    ).start()

    if wait_for_server():
        webview.create_window(
            "LINKDROP",
            "http://127.0.0.1:8765",
            width=1100,
            height=800,
            min_size=(850, 600),
            background_color="#101419",
        )
        webview.start()
    else:
        print("LINKDROP could not start.")
