from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from apps.accounts.models import (
    AuditLog,
    ClientAccount,
    Membership,
    Module,
    PermissionAction,
    RolePermission,
    User,
    UserActivationToken,
)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    ordering = ['email']
    list_display = ['email', 'role', 'is_active', 'is_blocked', 'is_archived', 'assigned_administrator']
    list_filter = ['role', 'is_active', 'is_blocked', 'is_archived', 'client_type']
    search_fields = ['email', 'first_name', 'last_name', 'dni_or_itin', 'company_name', 'tax_id']

    fieldsets = (
        ('Credentials', {'fields': ('email', 'password')}),
        ('Identity', {'fields': ('first_name', 'last_name', 'dni_or_itin', 'role', 'client_type')}),
        ('Client Assignment', {'fields': ('assigned_administrator',)}),
        ('Business Details', {'fields': ('company_name', 'tax_id', 'phone', 'address')}),
        ('Status', {'fields': ('is_active', 'is_staff', 'is_superuser', 'is_blocked', 'is_archived')}),
        ('Audit', {'fields': ('created_by', 'updated_by', 'last_login', 'last_login_ip', 'date_joined')}),
        ('Permissions', {'fields': ('groups', 'user_permissions')}),
    )

    add_fieldsets = (
        (
            None,
            {
                'classes': ('wide',),
                'fields': ('email', 'first_name', 'last_name', 'role', 'password1', 'password2'),
            },
        ),
    )


admin.site.register(Membership)
admin.site.register(AuditLog)
admin.site.register(Module)
admin.site.register(PermissionAction)
admin.site.register(RolePermission)
admin.site.register(UserActivationToken)
admin.site.register(ClientAccount)
