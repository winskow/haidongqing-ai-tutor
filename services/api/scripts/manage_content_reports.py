"""List and resolve AI content reports through the protected operations API."""

import argparse
import json
import os
import sys

import httpx

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="管理海冬青 AI 内容举报")
    parser.add_argument("--api-url", default=os.getenv("OPERATIONS_API_URL", "http://127.0.0.1:8000"))
    subparsers = parser.add_subparsers(dest="command", required=True)

    list_parser = subparsers.add_parser("list", help="读取举报队列")
    list_parser.add_argument("--status", choices=("pending", "reviewed", "resolved"))
    list_parser.add_argument("--limit", type=int, default=100)

    update_parser = subparsers.add_parser("update", help="更新一条举报")
    update_parser.add_argument("report_id")
    update_parser.add_argument("--status", required=True, choices=("reviewed", "resolved"))
    update_parser.add_argument("--message", help="向用户展示的处置说明；标记为 resolved 时必填")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    operations_key = os.getenv("OPERATIONS_API_KEY", "")
    if len(operations_key) < 32:
        print("请先在环境变量 OPERATIONS_API_KEY 中配置至少32位的运营审核密钥。", file=sys.stderr)
        return 2

    base_url = args.api_url.rstrip("/")
    headers = {"X-Operations-Key": operations_key}
    try:
        with httpx.Client(base_url=base_url, headers=headers, timeout=15) as client:
            if args.command == "list":
                response = client.get(
                    "/api/v1/operations/content-reports",
                    params={"limit": args.limit, **({"status": args.status} if args.status else {})},
                )
            else:
                response = client.patch(
                    f"/api/v1/operations/content-reports/{args.report_id}",
                    json={"status": args.status, "resolution_message": args.message},
                )
            response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        try:
            detail = exc.response.json().get("detail", exc.response.text)
        except ValueError:
            detail = exc.response.text
        print(f"请求失败（{exc.response.status_code}）：{detail}", file=sys.stderr)
        return 1
    except httpx.HTTPError as exc:
        print(f"无法连接运营审核接口：{exc}", file=sys.stderr)
        return 1

    print(json.dumps(response.json(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
