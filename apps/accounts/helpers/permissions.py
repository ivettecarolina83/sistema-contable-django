from apps.accounts.models import PermissionAction, RolePermission, User


def role_has_permission(role: str, module_slug: str, action_code: str) -> bool:
    return RolePermission.objects.filter(
        role=role,
        module__slug=module_slug,
        action__code=action_code,
        is_allowed=True,
        module__is_active=True,
        action__is_active=True,
    ).exists()


def user_has_permission(user: User, module_slug: str, action_code: str) -> bool:
    if not user.is_authenticated:
        return False
    return role_has_permission(user.role, module_slug, action_code)


def can_manage_financial_data(user: User) -> bool:
    if not user.is_authenticated:
        return False
    return user.role in [User.Role.MASTER, User.Role.ADMINISTRATOR]
