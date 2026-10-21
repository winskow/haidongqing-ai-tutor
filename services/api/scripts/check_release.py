"""Fail with a secret-free checklist when the API is not safe to release."""

import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings


def main() -> int:
    settings = Settings()
    errors = settings.production_configuration_errors()
    if settings.app_env != "production":
        errors.insert(0, "APP_ENV 必须设置为 production")
    if errors:
        print("发布前检查未通过：")
        for error in errors:
            print(f"- {error}")
        return 1
    print("发布前配置检查通过。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
