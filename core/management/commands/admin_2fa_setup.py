"""تفعيل/إعادة ضبط التحقق الثاني (TOTP) لحساب موظف.

الاستخدام:
  python manage.py admin_2fa_setup <username>            # يولّد سراً جديداً ويعرض رابط المسح
  python manage.py admin_2fa_setup <username> --code 123456   # يؤكد التفعيل برمز من التطبيق
  python manage.py admin_2fa_setup <username> --disable       # يعطّل التحقق الثاني

التفعيل لا يكتمل إلا بعد تأكيد رمز صحيح، حتى لا يُقفل الحساب بسرّ غير ممسوح.
"""
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError

from core.mfa import generate_secret, otpauth_uri, verify_totp
from core.models import AdminMFA


class Command(BaseCommand):
    help = "Enable/confirm/disable TOTP two-factor for a staff account."

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("--code", help="6-digit code from the authenticator app")
        parser.add_argument("--disable", action="store_true")

    def handle(self, *args, **options):
        user = User.objects.filter(username=options["username"], is_staff=True).first()
        if not user:
            raise CommandError("staff user not found")
        if options["disable"]:
            AdminMFA.objects.filter(user=user).delete()
            self.stdout.write(self.style.SUCCESS(f"2FA disabled for {user.username}"))
            return
        mfa = AdminMFA.objects.filter(user=user).first()
        if options["code"]:
            if not mfa:
                raise CommandError("run without --code first to generate a secret")
            if not verify_totp(mfa.secret, options["code"]):
                raise CommandError("invalid code - secret NOT confirmed")
            mfa.confirmed = True
            mfa.save(update_fields=["confirmed"])
            self.stdout.write(self.style.SUCCESS(
                f"2FA CONFIRMED and active for {user.username}. "
                "Keep a backup of the secret; losing it locks the account out of admin."))
            return
        if mfa:
            self.stdout.write(self.style.WARNING(
                f"2FA already set for {user.username}. Use --disable to reset."))
            return
        secret = generate_secret()
        AdminMFA.objects.create(user=user, secret=secret)
        self.stdout.write("Secret (base32): " + secret)
        self.stdout.write("Scan URI: " + otpauth_uri(secret, user.username))
        self.stdout.write(self.style.WARNING(
            "Scan/paste into an authenticator app, then confirm with: "
            f"python manage.py admin_2fa_setup {user.username} --code <6 digits>"))
