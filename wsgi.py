"""waitress 入口：waitress-serve --listen=127.0.0.1:8000 wsgi:app"""

from __future__ import annotations

from app import create_app

app = create_app()


if __name__ == "__main__":
    # 仅本机调试使用；生产由 systemd 调 waitress-serve 启动。
    app.run(host="127.0.0.1", port=8000, debug=True)
