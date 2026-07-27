from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class UserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError('The email is required')
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('role', User.Role.MASTER)
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)
        return self.create_user(email, password=password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    class Role(models.TextChoices):
        MASTER = 'MASTER', 'Master'
        ADMINISTRATOR = 'ADMINISTRATOR', 'Administrator'
        CLIENT = 'CLIENT', 'Client'

    class ClientType(models.TextChoices):
        NATURAL_PERSON = 'NATURAL_PERSON', 'Natural person'
        COMPANY = 'COMPANY', 'Company'

    email = models.EmailField(unique=True)
    first_name = models.CharField(max_length=150)
    last_name = models.CharField(max_length=150)
    dni_or_itin = models.CharField(max_length=30, blank=True)
    role = models.CharField(max_length=20, choices=Role.choices)
    client_type = models.CharField(max_length=20, choices=ClientType.choices, blank=True)
    company_name = models.CharField(max_length=255, blank=True)
    tax_id = models.CharField(max_length=50, blank=True)
    phone = models.CharField(max_length=50, blank=True)
    address = models.TextField(blank=True)
    assigned_administrator = models.ForeignKey(
        'self',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='assigned_clients',
        limit_choices_to={'role': Role.ADMINISTRATOR},
    )
    is_active = models.BooleanField(default=False)
    is_staff = models.BooleanField(default=False)
    is_blocked = models.BooleanField(default=False)
    is_archived = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)
    created_by = models.ForeignKey('self', null=True, blank=True, on_delete=models.SET_NULL, related_name='created_users')
    updated_by = models.ForeignKey('self', null=True, blank=True, on_delete=models.SET_NULL, related_name='updated_users')
    last_login_ip = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['first_name', 'last_name']

    objects = UserManager()

    def clean(self):
        super().clean()
        if self.role == self.Role.CLIENT:
            if not self.client_type:
                raise ValidationError({'client_type': 'Client type is required for CLIENT users.'})
            if not self.assigned_administrator:
                raise ValidationError({'assigned_administrator': 'CLIENT users must have one assigned administrator.'})
            if self.assigned_administrator and self.assigned_administrator.role != self.Role.ADMINISTRATOR:
                raise ValidationError({'assigned_administrator': 'Assigned user must be an ADMINISTRATOR.'})
        else:
            self.client_type = ''
            self.assigned_administrator = None

    def __str__(self):
        return f'{self.email} ({self.role})'

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['dni_or_itin'], condition=~Q(dni_or_itin=''), name='unique_nonempty_identity_document'
            ),
            models.UniqueConstraint(
                fields=['phone'], condition=~Q(phone=''), name='unique_nonempty_phone'
            ),
        ]


class ClientAccount(TimeStampedModel):
    """A separate accounting workspace, owned by one Client identity."""

    class AccountType(models.TextChoices):
        PERSONAL = 'NATURAL_PERSON', 'Personal'
        BUSINESS = 'COMPANY', 'Business'

    client = models.ForeignKey(User, on_delete=models.CASCADE, related_name='accounting_accounts')
    account_type = models.CharField(max_length=20, choices=AccountType.choices)
    assigned_administrator = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name='managed_accounting_accounts',
        limit_choices_to={'role': User.Role.ADMINISTRATOR},
    )
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='created_accounting_accounts')

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['client', 'account_type'], name='one_account_type_per_client')
        ]

    def clean(self):
        super().clean()
        if self.client.role != User.Role.CLIENT:
            raise ValidationError({'client': 'An accounting account must belong to a Client user.'})
        if self.assigned_administrator and self.assigned_administrator.role != User.Role.ADMINISTRATOR:
            raise ValidationError({'assigned_administrator': 'Assigned user must be an Administrator.'})


class Membership(TimeStampedModel):
    class Status(models.TextChoices):
        ACTIVE = 'ACTIVE', 'Active'
        PENDING = 'PENDING', 'Pending'
        OVERDUE = 'OVERDUE', 'Overdue'
        SUSPENDED = 'SUSPENDED', 'Suspended'
        ARCHIVED = 'ARCHIVED', 'Archived'

    client = models.OneToOneField(User, on_delete=models.CASCADE, related_name='membership', limit_choices_to={'role': User.Role.CLIENT})
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    start_date = models.DateField()
    end_date = models.DateField()
    grace_period_days = models.PositiveSmallIntegerField(default=2)
    monthly_fee = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=10, default='USD')
    manually_activated_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='manually_activated_memberships')
    activated_at = models.DateTimeField(null=True, blank=True)
    suspended_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)

    @property
    def grace_limit_date(self):
        return self.end_date + timezone.timedelta(days=self.grace_period_days)


class AuditLog(models.Model):
    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='audit_logs')
    action = models.CharField(max_length=120)
    model_name = models.CharField(max_length=120)
    object_id = models.CharField(max_length=64)
    description = models.TextField(blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class Module(TimeStampedModel):
    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=120, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)


class PermissionAction(TimeStampedModel):
    name = models.CharField(max_length=120)
    code = models.SlugField(max_length=120, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)


class RolePermission(TimeStampedModel):
    role = models.CharField(max_length=20, choices=User.Role.choices)
    module = models.ForeignKey(Module, on_delete=models.CASCADE, related_name='role_permissions')
    action = models.ForeignKey(PermissionAction, on_delete=models.CASCADE, related_name='role_permissions')
    is_allowed = models.BooleanField(default=False)

    class Meta:
        unique_together = ('role', 'module', 'action')


class UserActivationToken(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='activation_tokens')
    token = models.CharField(max_length=255, unique=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def is_expired(self):
        return timezone.now() > self.expires_at
