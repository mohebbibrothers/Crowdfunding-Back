"""آزمون فرمان `bootstrap_admin` — ساخت مدیر ارشد و هفت دستهٔ رسمی حرکت‌ها."""

from __future__ import annotations

from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
import pytest

from apps.campaigns.models import CampaignCategory
from apps.identity.choices import UserRole
from apps.identity.models import User

OFFICIAL_SLUGS = {
    "back-to-school",
    "sampad-talents",
    "employment",
    "medical-camp",
    "sports-space",
    "school-building",
    "mosque",
}


@pytest.mark.django_db
def test_creates_super_admin_and_seven_categories() -> None:
    """کاربر کارمند با نقش مدیر ارشد و دقیقاً هفت دستهٔ رسمی ساخته می‌شود."""
    out = StringIO()
    call_command(
        "bootstrap_admin",
        "--phone",
        "09121234567",
        "--password",
        "Ramz-e-Ghavi-1404",
        stdout=out,
    )

    user = User.objects.get(phone="09121234567")
    assert user.role == UserRole.SUPER_ADMIN
    assert user.is_staff and user.is_superuser and user.is_active
    assert user.check_password("Ramz-e-Ghavi-1404")

    slugs = set(CampaignCategory.objects.filter(is_active=True).values_list("slug", flat=True))
    assert slugs >= OFFICIAL_SLUGS
    assert "ورود به پنل با همین شماره: 09121234567" in out.getvalue()


@pytest.mark.django_db
def test_phone_is_normalized_to_iranian_format() -> None:
    """شماره با پیشوند بین‌المللی یا ارقام فارسی هم به قالب ۰۹ استاندارد می‌شود."""
    call_command(
        "bootstrap_admin",
        "--phone",
        "+989121234567",
        "--password",
        "Ramz-e-Ghavi-1404",
        stdout=StringIO(),
    )
    assert User.objects.filter(phone="09121234567").exists()

    call_command(
        "bootstrap_admin",
        "--phone",
        "۰۹۳۵۹۸۷۶۵۴۳",
        "--password",
        "Ramz-e-Ghavi-1404",
        stdout=StringIO(),
    )
    assert User.objects.filter(phone="09359876543").exists()


@pytest.mark.django_db
def test_fixes_legacy_non_canonical_phone_without_creating_duplicate() -> None:
    """رکورد قدیمی با شمارهٔ غیراستاندارد اصلاح می‌شود، نه اینکه رکورد دوم ساخته شود."""
    legacy = User.objects.create(phone="9121234567")
    legacy.set_password("Old-Pass-1234")
    legacy.save()

    out = StringIO()
    call_command(
        "bootstrap_admin",
        "--phone",
        "09121234567",
        "--password",
        "Ramz-e-Ghavi-1404",
        stdout=out,
    )

    assert User.objects.filter(phone__endswith="121234567").count() == 1
    legacy.refresh_from_db()
    assert legacy.phone == "09121234567"
    assert legacy.is_staff and legacy.check_password("Ramz-e-Ghavi-1404")
    assert "اصلاح شد" in out.getvalue()


@pytest.mark.django_db
def test_promote_only_keeps_existing_password() -> None:
    """با `--promote-only` گذرواژه دست‌نخورده می‌ماند و فقط نقش ارتقا می‌یابد."""
    user = User.objects.create(phone="09121234567", role=UserRole.DONOR)
    user.set_password("Old-Pass-1234")
    user.save()

    call_command(
        "bootstrap_admin",
        "--phone",
        "09121234567",
        "--password",
        "Ramz-e-Ghavi-1404",
        "--promote-only",
        stdout=StringIO(),
    )

    user.refresh_from_db()
    assert user.role == UserRole.SUPER_ADMIN
    assert user.is_staff
    assert user.check_password("Old-Pass-1234")


@pytest.mark.django_db
def test_deactivate_others_keeps_only_official_categories() -> None:
    """`--deactivate-others` دسته‌های قدیمی را غیرفعال می‌کند و حرکت‌ها را دست نمی‌زند."""
    stale = CampaignCategory.objects.create(title="درمان و سلامت کودکان", slug="health-care")

    call_command(
        "bootstrap_admin",
        "--phone",
        "09121234567",
        "--password",
        "Ramz-e-Ghavi-1404",
        "--deactivate-others",
        stdout=StringIO(),
    )

    stale.refresh_from_db()
    assert stale.is_active is False
    active = set(CampaignCategory.objects.filter(is_active=True).values_list("slug", flat=True))
    assert active == OFFICIAL_SLUGS


@pytest.mark.django_db
def test_list_prints_staff_members_and_stops() -> None:
    """`--list` فقط گزارش می‌دهد و کاربر تازه نمی‌سازد."""
    call_command(
        "bootstrap_admin",
        "--phone",
        "09121234567",
        "--password",
        "Ramz-e-Ghavi-1404",
        stdout=StringIO(),
    )
    before = User.objects.count()

    out = StringIO()
    call_command("bootstrap_admin", "--list", stdout=out)
    assert "09121234567" in out.getvalue()
    assert "super_admin" in out.getvalue()
    assert User.objects.count() == before


@pytest.mark.django_db
def test_list_with_empty_database_warns() -> None:
    """پایگاه دادهٔ خالی پیام راهنما می‌دهد، نه خطا."""
    out = StringIO()
    call_command("bootstrap_admin", "--list", stdout=out)
    assert "هیچ کاربر کارمندی وجود ندارد" in out.getvalue()


@pytest.mark.django_db
def test_rejects_invalid_phone_and_short_password() -> None:
    """شمارهٔ نامعتبر و گذرواژهٔ کوتاه با پیام فارسی رد می‌شوند."""
    with pytest.raises(CommandError, match="نامعتبر"):
        call_command("bootstrap_admin", "--phone", "12345", "--password", "Ramz-e-Ghavi-1404")

    with pytest.raises(CommandError, match="۸ کاراکتر"):
        call_command("bootstrap_admin", "--phone", "09121234567", "--password", "short")

    with pytest.raises(CommandError, match="لازم است"):
        call_command("bootstrap_admin", "--phone", "09121234567")


@pytest.mark.django_db
def test_duplicate_records_raise_clear_error() -> None:
    """اگر دو رکورد با دو قالب شماره وجود داشته باشد، فرمان با پیام روشن متوقف می‌شود."""
    User.objects.create(phone="09121234567")
    User.objects.create(phone="9121234567")

    with pytest.raises(CommandError, match="دو رکورد"):
        call_command(
            "bootstrap_admin",
            "--phone",
            "09121234567",
            "--password",
            "Ramz-e-Ghavi-1404",
        )
