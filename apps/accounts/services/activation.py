import secrets
from datetime import timedelta

from django.utils import timezone

from apps.accounts.models import UserActivationToken


def generate_activation_token(user, expires_in_hours: int = 48) -> UserActivationToken:
    token = secrets.token_urlsafe(48)
    expires_at = timezone.now() + timedelta(hours=expires_in_hours)
    return UserActivationToken.objects.create(user=user, token=token, expires_at=expires_at)


def send_activation_email_placeholder(user, token_obj: UserActivationToken) -> None:
    # Placeholder for future async email integration.
    print(f'[placeholder] Activation email for {user.email}: token={token_obj.token}')


def activate_user_from_token(raw_token: str) -> UserActivationToken | None:
    token_obj = UserActivationToken.objects.filter(token=raw_token, used_at__isnull=True).first()
    if token_obj is None:
        return None
    if token_obj.expires_at < timezone.now():
        return None
    user = token_obj.user
    user.is_active = True
    user.save(update_fields=['is_active', 'updated_at'])
    token_obj.used_at = timezone.now()
    token_obj.save(update_fields=['used_at'])
    return token_obj
