"""راه‌اندازی مدیر ارشد و دسته‌بندی‌های رسمی — یک‌بار روی هاست اجرا می‌شود.

نمونه:
    python manage.py bootstrap_admin \
        --phone 09121234567 --password 'Ramz-e-Ghavi-1404' \
        --first-name مدیر --last-name سامانه

کارهایی که انجام می‌دهد (همه تکرارپذیر و بی‌خطر برای اجرای دوباره):
  ۱) کاربر کارمند با نقش «مدیر ارشد» را می‌سازد یا اگر بود، به‌روزش می‌کند.
  ۲) هفت دسته‌بندی رسمی حرکت‌ها را می‌سازد یا اگر بودند، به‌روز می‌کند.
  ۳) گزارش کوتاهی چاپ می‌کند تا از درستی کار مطمئن شوید.

چرا فرمان و نه اسکریپت curl: در سرور، توکن ادمین وجود ندارد و ورود کارکنان
نیازمند TOTP است؛ اما shell جنگو مستقیم به پایگاه داده دسترسی دارد.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.campaigns.models import CampaignCategory
from apps.core.errors import ValidationError as DomainValidationError
from apps.identity.choices import UserRole
from apps.identity.models import User
from apps.identity.validators import normalize_phone

# دسته‌های رسمی؛ نامک و آیکون عیناً با نگاشت فرانت هم‌خوان است
# (src/components/ui/category-icon.tsx).
CATEGORIES: list[dict[str, Any]] = [
    {
        "slug": "back-to-school",
        "title": "بازگشت به تحصیل ترک‌تحصیلی‌ها",
        "icon_name": "back-to-school",
        "display_order": 10,
    },
    {
        "slug": "sampad-talents",
        "title": "هدایت دانش‌آموزان محروم نخبه به مدارس سمپاد",
        "icon_name": "award",
        "display_order": 20,
    },
    {
        "slug": "employment",
        "title": "ایجاد اشتغال برای محرومین",
        "icon_name": "briefcase",
        "display_order": 30,
    },
    {
        "slug": "medical-camp",
        "title": "برگزاری اردوی پزشکی در مناطق محروم",
        "icon_name": "stethoscope",
        "display_order": 40,
    },
    {
        "slug": "sports-space",
        "title": "ساخت فضای ورزشی در مناطق محروم",
        "icon_name": "sports-hall",
        "display_order": 50,
    },
    {
        "slug": "school-building",
        "title": "ساخت مدرسه در مناطق محروم",
        "icon_name": "school-building",
        "display_order": 60,
    },
    {
        "slug": "mosque",
        "title": "تجهیز و تکمیل ساخت مسجد",
        "icon_name": "mosque",
        "display_order": 70,
    },
]


class Command(BaseCommand):
    """ساخت/به‌روزرسانی مدیر ارشد و دسته‌بندی‌های رسمی."""

    help = "ایجاد مدیر ارشد (کارمند) و هفت دسته‌بندی رسمی حرکت‌ها"

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--phone",
            default="",
            help="شماره موبایل مدیر، مثل 09121234567 (یا +98912…؛ خودکار استاندارد می‌شود)",
        )
        parser.add_argument("--password", default="", help="گذرواژهٔ ورود پنل ادمین")
        parser.add_argument("--first-name", default="مدیر", help="نام")
        parser.add_argument("--last-name", default="سامانه", help="نام خانوادگی")
        parser.add_argument(
            "--promote-only",
            action="store_true",
            help="فقط نقش کاربر موجود را ارتقا بده (گذرواژه را عوض نکن)",
        )
        parser.add_argument(
            "--list",
            action="store_true",
            help="فقط فهرست کاربران کارمند موجود را چاپ کن و خارج شو (برای عیب‌یابی ورود)",
        )
        parser.add_argument(
            "--deactivate-others",
            action="store_true",
            help=(
                "همهٔ دسته‌بندی‌هایی که در فهرست رسمی نیستند غیرفعال کن تا صفحهٔ "
                "حرکت‌ها فقط همان هفت دسته را نشان دهد (حرکت‌های موجود دست‌نخورده می‌مانند)"
            ),
        )

    def _list_staff(self) -> None:
        staff = User.objects.filter(is_staff=True).order_by("-created_at")
        if not staff:
            self.stdout.write(
                self.style.WARNING("هیچ کاربر کارمندی وجود ندارد؛ با همین فرمان یکی بسازید.")
            )
            return
        self.stdout.write(self.style.SUCCESS(f"{len(staff)} کاربر کارمند:"))
        for user in staff:
            self.stdout.write(
                f"  • {user.phone}  |  نقش: {user.role}  |  staff={user.is_staff}"
                f"  |  superuser={user.is_superuser}  |  فعال={user.is_active}"
                f"  |  گذرواژه دارد: {user.has_usable_password()}"
            )

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        del args
        if options["list"]:
            self._list_staff()
            return

        raw_phone = str(options["phone"]).strip()
        password = str(options["password"])
        if not raw_phone or not password:
            raise CommandError(
                "برای ساخت مدیر، هم --phone و هم --password لازم است "
                "(برای دیدن کاربران موجود: --list)."
            )
        try:
            phone = normalize_phone(raw_phone)
        except DomainValidationError as exc:
            raise CommandError(f"شمارهٔ موبایل نامعتبر است: {exc}") from exc
        if len(password) < 8:
            raise CommandError("گذرواژه باید دست‌کم ۸ کاراکتر باشد.")

        # نسخه‌های دیگرِ همان شماره که ممکن است قبلاً ذخیره شده باشند
        variants = {
            raw_phone,
            phone,
            "0" + phone[1:] if phone.startswith("0") else phone,
            "+98" + phone[1:],
            "98" + phone[1:],
            phone[1:],
        }

        existing = User.objects.filter(phone__in=variants).first()
        clash_qs = User.objects.filter(phone=phone)
        if existing is not None:
            clash_qs = clash_qs.exclude(pk=existing.pk)
        if existing is not None and clash_qs.exists():
            raise CommandError(
                f"دو رکورد با شمارهٔ یکسان وجود دارد («{existing.phone}» و «{phone}»). "
                "ابتدا رکورد تکراری را از پنل جنگو حذف کنید."
            )
        user, created = User.objects.get_or_create(
            phone=existing.phone if existing else phone,
            defaults={
                "first_name": options["first_name"],
                "last_name": options["last_name"],
                "role": UserRole.SUPER_ADMIN,
                "is_staff": True,
                "is_superuser": True,
                "is_active": True,
            },
        )

        if existing and existing.phone != phone:
            # شمارهٔ ذخیره‌شده با قالب استاندارد یکی نیست؛ همان رکورد اصلاح می‌شود
            # تا «ورود با 09xxxxxxxxx» قطعاً کار کند.
            user.phone = phone
            self.stdout.write(
                self.style.WARNING(f"شمارهٔ ذخیره‌شده از «{existing.phone}» به «{phone}» اصلاح شد.")
            )

        if not created:
            user.role = UserRole.SUPER_ADMIN
            user.is_staff = True
            user.is_superuser = True
            user.is_active = True
            if not options["promote_only"]:
                user.set_password(password)
            user.save()

        if created and not options["promote_only"]:
            user.set_password(password)
            user.save(update_fields=["password"])

        self.stdout.write(
            self.style.SUCCESS(
                f"{'ساخته شد' if created else 'به‌روز شد'}: {user.phone} "
                f"(نقش {user.role}، staff={user.is_staff})"
            )
        )
        self.stdout.write(f"ورود به پنل با همین شماره: {user.phone}")

        official_slugs = {spec["slug"] for spec in CATEGORIES}
        for spec in CATEGORIES:
            category, cat_created = CampaignCategory.objects.update_or_create(
                slug=spec["slug"],
                defaults={
                    "title": spec["title"],
                    "icon_name": spec["icon_name"],
                    "display_order": spec["display_order"],
                    "is_active": True,
                },
            )
            self.stdout.write(
                f"  {'＋' if cat_created else '↻'} {category.title}  ({category.slug})"
            )

        if options["deactivate_others"]:
            stale = CampaignCategory.objects.exclude(slug__in=official_slugs).filter(is_active=True)
            count = 0
            for category in stale:
                category.is_active = False
                category.save(update_fields=["is_active"])
                count += 1
                self.stdout.write(f"  − غیرفعال شد: {category.title}  ({category.slug})")
            self.stdout.write(
                self.style.SUCCESS(f"{count} دسته‌بندی خارج از فهرست رسمی غیرفعال شد.")
            )

        self.stdout.write("")
        self.stdout.write(
            self.style.WARNING(
                "گام بعدی: ورود به /admin سایت با همین شماره و گذرواژه، سپس ثبت "
                "اپلیکیشن Authenticator با QR (الزام TOTP برای کارکنان)."
            )
        )
