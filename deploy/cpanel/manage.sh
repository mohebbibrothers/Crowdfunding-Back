#!/usr/bin/env bash
# ==============================================================================
# Crowdfunding-Back — اجرای فرمان‌های مدیریت جنگو روی هاست سی‌پنل
#
# چرا این فایل لازم است: `src/manage.py` به‌طور پیش‌فرض تنظیمات «development» را
# بار می‌کند، در حالی که سایت با `config.settings.production` و بانک اطلاعاتی
# معرفی‌شده در `.env` اجرا می‌شود. اجرای فرمان بدون این تنظیمات یعنی نوشتن در
# یک دیتابیس دیگر — دقیقاً همان چیزی که باعث می‌شود «کاربر ساخته شود ولی ورود
# کار نکند». این اسکریپت همان محیط Passenger را بازسازی می‌کند.
#
# نمونه‌ها:
#   bash deploy/cpanel/manage.sh bootstrap_admin --list
#   bash deploy/cpanel/manage.sh bootstrap_admin \
#        --phone 09121234567 --password 'Ramz-e-Ghavi-1404' --deactivate-others
#   bash deploy/cpanel/manage.sh migrate
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

# تشخیص مفسر پایتون: محیط مجازی فعال، .venv محلی، یا python3 سیستم
if [[ -n "${VIRTUAL_ENV:-}" && -x "${VIRTUAL_ENV}/bin/python" ]]; then
    PYTHON_BIN="${VIRTUAL_ENV}/bin/python"
elif [[ -x "${REPO_ROOT}/.venv/bin/python" ]]; then
    PYTHON_BIN="${REPO_ROOT}/.venv/bin/python"
else
    PYTHON_BIN="$(command -v python3)"
fi

export PYTHONPATH="${REPO_ROOT}/src:${PYTHONPATH:-}"
# عمداً متغیر محیطیِ ارث‌رسیده را نادیده می‌گیریم: اگر در نشست ترمینال
# DJANGO_SETTINGS_MODULE=development مانده باشد، فرمان در دیتابیس دیگری
# اجرا می‌شد. برای تغییر آگاهانه: CF_SETTINGS_MODULE=…
export DJANGO_SETTINGS_MODULE="${CF_SETTINGS_MODULE:-config.settings.production}"

if [[ -f "${REPO_ROOT}/.env" ]]; then
    set -a
    # shellcheck disable=SC1091
    source "${REPO_ROOT}/.env"
    set +a
fi

if [[ -z "${DJANGO_SECRET_KEY:-}" ]]; then
    echo "✗ متغیرهای محیطی پیدا نشد (DJANGO_SECRET_KEY خالی است)." >&2
    echo "  فایل ${REPO_ROOT}/.env را بررسی کنید یا ابتدا آن را source کنید." >&2
    exit 1
fi

cd "${REPO_ROOT}"
exec "${PYTHON_BIN}" - "$@" <<'PY'
"""اجرای فرمان مدیریتی با همان سازگاری درایور MySQL که passenger_wsgi.py دارد."""

from __future__ import annotations

import os
import sys
from pathlib import Path

REPO_ROOT = Path.cwd()
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

# سازگاری دوگانه درایور، عیناً مثل deploy/cpanel/passenger_wsgi.py
try:
    import MySQLdb  # noqa: F401
except ImportError:
    import pymysql

    pymysql.version_info = (2, 2, 7, "final", 0)
    pymysql.install_as_MySQLdb()

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.production")

from django.conf import settings  # noqa: E402
from django.core.management import execute_from_command_line  # noqa: E402

database = settings.DATABASES.get("default", {})
print(
    f"→ {os.environ.get('DJANGO_SETTINGS_MODULE')} | "
    f"دیتابیس: {database.get('HOST') or 'localhost'}/{database.get('NAME')}",
    file=sys.stderr,
)

execute_from_command_line(["manage.py", *sys.argv[1:]])
PY
