from django.utils import timezone

from apps.accounts.models import Membership, User


def is_membership_in_grace_period(membership: Membership) -> bool:
    if not membership.end_date:
        return False
    current_date = timezone.now().date()
    return membership.end_date < current_date <= membership.grace_limit_date


def is_membership_expired(membership: Membership) -> bool:
    if not membership.end_date:
        return False
    current_date = timezone.now().date()
    return current_date > membership.grace_limit_date


def client_access_allowed(client: User) -> bool:
    if client.role != User.Role.CLIENT:
        return False
    membership = getattr(client, 'membership', None)
    if membership is None:
        return False
    if client.is_blocked or client.is_archived or not client.is_active:
        return False
    if membership.status in [Membership.Status.SUSPENDED, Membership.Status.ARCHIVED]:
        return False
    return not is_membership_expired(membership)


def sync_client_block_status(client: User) -> bool:
    membership = getattr(client, 'membership', None)
    if membership is None or client.role != User.Role.CLIENT:
        return False
    should_block = membership.status == Membership.Status.SUSPENDED or is_membership_expired(membership)
    if client.is_blocked != should_block:
        client.is_blocked = should_block
        client.save(update_fields=['is_blocked', 'updated_at'])
    return should_block
