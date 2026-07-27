"""Explicit access rules for the user-administration module."""

from apps.accounts.models import User


ROLE_RULES = {
    User.Role.MASTER: {
        "label": "Master",
        "description": "Full control of the workspace and user access.",
        "permissions": (
            "Create, edit, archive and reactivate administrators and clients",
            "Assign or reassign clients to an administrator",
            "Resend a client or administrator activation invitation",
            "View the complete audit trail",
        ),
    },
    User.Role.ADMINISTRATOR: {
        "label": "Administrator",
        "description": "Works only with the clients assigned by a Master.",
        "permissions": (
            "Create clients and invite them to activate their account",
            "View and update only assigned clients",
            "Review client-submitted accounting movements",
            "Cannot create Masters, delete users, or access other administrators' clients",
        ),
    },
    User.Role.CLIENT: {
        "label": "Client",
        "description": "Owns one personal or business account and has limited access.",
        "permissions": (
            "Create and edit own accounting movements while they are drafts",
            "Submit movements for administrator review",
            "View reports and approved records",
            "Cannot delete users or modify submitted and approved records",
        ),
    },
}


def can_manage_user(actor: User, target: User) -> bool:
    if not actor.is_authenticated or actor.is_blocked or actor.is_archived:
        return False
    if actor.role == User.Role.MASTER:
        return True
    if actor.role == User.Role.ADMINISTRATOR:
        return target.role == User.Role.CLIENT and target.assigned_administrator_id == actor.id
    return False


def can_create_role(actor: User, role: str) -> bool:
    if not actor.is_authenticated or actor.is_blocked or actor.is_archived:
        return False
    if actor.role == User.Role.MASTER:
        return role in {User.Role.ADMINISTRATOR, User.Role.CLIENT}
    return actor.role == User.Role.ADMINISTRATOR and role == User.Role.CLIENT
