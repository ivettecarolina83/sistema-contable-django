from apps.accounts.models import User


def is_master(user: User) -> bool:
    return user.is_authenticated and user.role == User.Role.MASTER


def is_administrator(user: User) -> bool:
    return user.is_authenticated and user.role == User.Role.ADMINISTRATOR


def is_client(user: User) -> bool:
    return user.is_authenticated and user.role == User.Role.CLIENT


def get_dashboard_route_by_role(user: User) -> str:
    if not user.is_authenticated:
        return 'login'
    if user.role == User.Role.MASTER:
        return 'dashboard:master'
    if user.role == User.Role.ADMINISTRATOR:
        return 'dashboard:administrator'
    return 'dashboard:client'
