"""生成管理员密码哈希与随机密钥。

用法：
    python -m app.passwd                 # 交互输入，输出 scrypt 哈希
    python -m app.passwd '明文密码'       # 命令行传入（会留在 shell 历史里）
    python -m app.passwd --secret        # 生成会话签名密钥
"""

from __future__ import annotations

import argparse
import getpass
import secrets
import sys

from .auth import hash_password


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成管理员密码哈希或会话密钥")
    parser.add_argument("password", nargs="?", help="管理员密码；省略则交互输入")
    parser.add_argument("--secret", action="store_true", help="改为输出会话签名密钥")
    args = parser.parse_args(argv)

    if args.secret:
        print(secrets.token_urlsafe(48))
        return 0

    password = args.password
    if password is None:
        password = getpass.getpass("管理员密码：")
        if password != getpass.getpass("再次输入："):
            print("两次输入不一致", file=sys.stderr)
            return 1
    if not password:
        print("密码不能为空", file=sys.stderr)
        return 1
    print(hash_password(password))
    return 0


if __name__ == "__main__":
    sys.exit(main())
