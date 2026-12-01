#!/usr/bin/env python3
"""Send one SMTP smoke-test message. Ask for credentials locally, never persist them."""

import argparse
from datetime import datetime, timezone
from getpass import getpass
from html import escape
import json
from pathlib import Path
import sys

import digest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sender", required=True)
    parser.add_argument("--to", required=True)
    parser.add_argument("--host", default="smtp.qq.com")
    parser.add_argument("--port", type=int, default=465)
    parser.add_argument("--mode", choices=("ssl", "starttls"), default="ssl")
    parser.add_argument("--status-file", type=Path, help="Optional local result, no addresses or credentials.")
    args = parser.parse_args(argv)
    env = {"SMTP_HOST": args.host, "SMTP_PORT": str(args.port), "SMTP_MODE": args.mode,
           "SMTP_USERNAME": args.sender, "MAIL_TO": args.to}
    status = {"smtp_accepted": False, "tested_at": digest.trending.iso(datetime.now(timezone.utc))}
    try:
        # Validate addresses before asking for a credential.
        digest.addresses(args.sender)
        digest.addresses(args.to)
        print(f"将通过 {args.host}:{args.port} 给 {args.to} 发送一封测试邮件。")
        print("授权码只在当前进程内使用，不保存、不打印。输入后按回车；Ctrl+C 取消。")
        env["SMTP_PASSWORD"] = getpass("SMTP 授权码（输入不可见）: ").replace(" ", "")
        settings = digest.smtp_settings(env)
        text = "GitHub 热榜助手：这是一封测试邮件，用于验证 SMTP 配置。\n" + status["tested_at"]
        digest.send("[GitHub 热榜助手] SMTP 测试", text, "<p>" + escape(text).replace("\n", "<br>") + "</p>", settings)
        status["smtp_accepted"] = True
        print("SMTP 服务器已接受邮件，请在收件箱或垃圾邮件中确认是否收到。")
    except KeyboardInterrupt:
        print("\n已取消，未确认发送。")
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
    finally:
        env.pop("SMTP_PASSWORD", None)
        if args.status_file:
            args.status_file.parent.mkdir(parents=True, exist_ok=True)
            args.status_file.write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if status["smtp_accepted"] else 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
