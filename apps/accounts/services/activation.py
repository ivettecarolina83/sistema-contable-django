import hashlib
import secrets
from datetime import timedelta

from django.core.mail import send_mail
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import AuditLog, User, UserActivationToken


ACTIVATION_LIFETIME_HOURS = 24


def _token_digest(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_activation_token(user: User, issued_by: User | None = None) -> tuple[UserActivationToken, str]:
    """Issue a single secure link and invalidate every earlier unused link."""
    now = timezone.now()
    UserActivationToken.objects.filter(user=user, used_at__isnull=True).update(used_at=now)
    raw_token = secrets.token_urlsafe(48)
    token_obj = UserActivationToken.objects.create(
        user=user,
        token=_token_digest(raw_token),
        expires_at=now + timedelta(hours=ACTIVATION_LIFETIME_HOURS),
    )
    AuditLog.objects.create(
        user=issued_by,
        action="ACTIVATION_LINK_ISSUED",
        model_name="User",
        object_id=str(user.pk),
        description=f"Activation link issued for {user.email}; expires in 24 hours.",
    )
    return token_obj, raw_token


def send_activation_email(user: User, raw_token: str, request=None) -> None:
    """Send the activation link; development prints the email in the console."""
    relative_url = reverse("accounts:activate", kwargs={"token": raw_token})
    activation_url = request.build_absolute_uri(relative_url) if request else relative_url
    send_mail(
        subject="Activate your Ledgerly account",
        message=(
            f"Hello {user.first_name},\n\n"
            f"Activate your account within 24 hours: {activation_url}\n\n"
            "For your security, this link can be used once."
        ),
        from_email=None,
        recipient_list=[user.email],
        fail_silently=False,
    )


def activate_user_from_token(raw_token: str, password: str | None = None) -> UserActivationToken | None:
    token_obj = UserActivationToken.objects.filter(
        token=_token_digest(raw_token), used_at__isnull=True
    ).first()
    if token_obj is None or token_obj.expires_at < timezone.now():
        return None

    user = token_obj.user
    if password:
        user.set_password(password)
    user.is_active = True
    user.save(update_fields=["password", "is_active", "updated_at"])
    token_obj.used_at = timezone.now()
    token_obj.save(update_fields=["used_at"])
    AuditLog.objects.create(
        user=user,
        action="ACCOUNT_ACTIVATED",
        model_name="User",
        object_id=str(user.pk),
        description="Account activated from a one-time invitation link.",
    )
    return token_obj
