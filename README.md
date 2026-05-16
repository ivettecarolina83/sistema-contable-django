# sistema-contable-django

## Accounts & Access Control Foundation

This project now includes a foundational `accounts` app at `apps/accounts` with a custom user model and role-based access architecture.

### Roles

- **MASTER**
  - Full system access.
  - Can manage all users and reassign clients between administrators.
  - Can access memberships, dashboards, and audit logs.
- **ADMINISTRATOR**
  - Can create/manage assigned client users.
  - Can manage accounting/financial data for assigned clients.
  - Cannot create/delete MASTER users.
  - Cannot reassign clients to another administrator.
- **CLIENT**
  - External paying customer with restricted, read-only access to own data.
  - Cannot create/edit/delete accounting records.
  - Cannot access other clients, staff tools, or audit logs.

### User model (`accounts.User`)

- Authentication via **email** (`USERNAME_FIELD`).
- Role field (`MASTER`, `ADMINISTRATOR`, `CLIENT`).
- Client metadata (`client_type`, company/tax/contact fields).
- Status controls (`is_active`, `is_blocked`, `is_archived`, `is_staff`).
- Traceability fields (`created_by`, `updated_by`, `last_login_ip`, timestamps).
- Client assignment (`assigned_administrator`) with validation so each CLIENT has one administrator and cannot belong to multiple administrators.

### Membership model

`Membership` is a one-to-one model for CLIENT users and supports:

- Status lifecycle (`ACTIVE`, `PENDING`, `OVERDUE`, `SUSPENDED`, `ARCHIVED`).
- Start/end dates and 2-day grace period (default).
- Manual activation/suspension fields and audit context.
- Future payment integrations (fee/currency fields prepared).

Membership helper utilities are prepared to:

- Detect grace-period and expired memberships.
- Block client access after grace period.
- Synchronize `User.is_blocked` from membership state.

### Flexible permissions foundation

- `Module`: logical system module (active/inactive).
- `PermissionAction`: reusable action catalog.
- `RolePermission`: role-to-module/action matrix (`is_allowed`).

Helpers included:

- Role checks (`is_master`, `is_administrator`, `is_client`).
- Dashboard route helper by role.
- Permission checks by module/action.
- Financial-data write access gate (MASTER/ADMINISTRATOR only).

### Audit foundation

`AuditLog` model stores:

- Who acted, action, model, object id, description, IP, timestamp.

This is the baseline for traceability of high-value operations.

### Account activation flow foundation

- `UserActivationToken` stores secure token, expiration, usage timestamp.
- Service placeholders provided for:
  - Token generation.
  - Activation email sending (placeholder only; no real email yet).
  - User activation from token (with expiry validation).

### Settings

- `AUTH_USER_MODEL = "accounts.User"` configured in `core/settings.py`.
- `apps.accounts` added to `INSTALLED_APPS`.

### Current scope exclusions

Not implemented yet by design:

- Accounting transaction modules.
- OCR/document scanning/upload pipeline.
- Payment gateway integrations (Stripe/PayPal/etc).
- Full frontend dashboards.
