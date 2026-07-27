from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import AuditLog, ClientAccount, User
from apps.accounts.policy import can_create_role, can_manage_user
from apps.accounts.services.activation import ACTIVATION_LIFETIME_HOURS, generate_activation_token


class UserAccessRulesTests(TestCase):
    def setUp(self):
        self.master = User.objects.create_user(
            email="master@example.com", password="Strong-pass-123", first_name="Master", last_name="User", role=User.Role.MASTER, is_active=True
        )
        self.administrator = User.objects.create_user(
            email="admin@example.com", password="Strong-pass-123", first_name="Admin", last_name="User", role=User.Role.ADMINISTRATOR, is_active=True
        )
        self.client = User.objects.create_user(
            email="client@example.com", first_name="Client", last_name="User", role=User.Role.CLIENT,
            client_type=User.ClientType.NATURAL_PERSON, assigned_administrator=self.administrator
        )

    def test_role_boundaries(self):
        self.assertTrue(can_create_role(self.master, User.Role.ADMINISTRATOR))
        self.assertTrue(can_create_role(self.administrator, User.Role.CLIENT))
        self.assertFalse(can_create_role(self.administrator, User.Role.ADMINISTRATOR))
        self.assertTrue(can_manage_user(self.administrator, self.client))
        self.assertFalse(can_manage_user(self.client, self.administrator))

    def test_resend_invalidates_old_link_and_uses_24_hours(self):
        first_token, _ = generate_activation_token(self.client, self.master)
        second_token, _ = generate_activation_token(self.client, self.master)
        first_token.refresh_from_db()
        self.assertIsNotNone(first_token.used_at)
        self.assertIsNone(second_token.used_at)
        lifetime = second_token.expires_at - timezone.now()
        self.assertLessEqual(lifetime.total_seconds(), ACTIVATION_LIFETIME_HOURS * 3600)
        self.assertGreater(lifetime.total_seconds(), (ACTIVATION_LIFETIME_HOURS - 1) * 3600)


class InitialMasterSetupTests(TestCase):
    def test_initial_master_setup_creates_one_master_and_signs_in(self):
        response = self.client.post(
            "/setup/master/",
            {
                "first_name": "Ivette",
                "last_name": "Carolina",
                "email": "master@example.com",
                "password": "Very-strong-password-456",
                "password_confirmation": "Very-strong-password-456",
            },
        )
        self.assertRedirects(response, "/dashboard/")
        master = User.objects.get(email="master@example.com")
        self.assertEqual(master.role, User.Role.MASTER)
        self.assertTrue(master.is_active)

    def test_initial_master_setup_is_closed_after_first_master(self):
        User.objects.create_user(
            email="master@example.com", password="Strong-pass-123", first_name="Master", last_name="User",
            role=User.Role.MASTER, is_active=True
        )
        response = self.client.get("/setup/master/")
        self.assertEqual(response.status_code, 404)


class MasterInvitationTests(TestCase):
    def setUp(self):
        self.master = User.objects.create_user(
            email="master@example.com", password="Strong-pass-123", first_name="Master", last_name="User",
            role=User.Role.MASTER, is_active=True
        )
        self.client.force_login(self.master)

    def test_master_can_invite_administrator(self):
        response = self.client.post(
            "/users/invite/",
            {
                "role": User.Role.ADMINISTRATOR,
                "identity_document_type": "ITIN",
                "first_name": "Maria",
                "last_name": "Reyes",
                "dni_or_itin": "123456789",
                "email": "maria@example.com",
                "phone": "+1 202 555 0100",
            },
        )
        self.assertRedirects(response, "/users/invite/")
        administrator = User.objects.get(email="maria@example.com")
        self.assertFalse(administrator.is_active)
        self.assertEqual(administrator.role, User.Role.ADMINISTRATOR)
        self.assertEqual(administrator.created_by, self.master)
        self.assertEqual(administrator.activation_tokens.count(), 1)
        self.assertTrue(AuditLog.objects.filter(action="USER_INVITED", object_id=str(administrator.pk)).exists())

    def test_invitation_normalizes_valid_us_phone_and_identifier(self):
        response = self.client.post(
            "/users/invite/",
            {
                "role": User.Role.ADMINISTRATOR,
                "identity_document_type": "ITIN",
                "first_name": "Phone",
                "last_name": "Test",
                "dni_or_itin": "123-456-789",
                "email": "phone@example.com",
                "phone": "(202) 555-0123",
            },
        )
        self.assertRedirects(response, "/users/invite/")
        invited = User.objects.get(email="phone@example.com")
        self.assertEqual(invited.dni_or_itin, "123456789")
        self.assertEqual(invited.phone, "+12025550123")

    def test_invitation_rejects_invalid_phone_or_identifier(self):
        response = self.client.post(
            "/users/invite/",
            {
                "role": User.Role.ADMINISTRATOR,
                "identity_document_type": "ITIN",
                "first_name": "Invalid",
                "last_name": "Test",
                "dni_or_itin": "12345",
                "email": "invalid@example.com",
                "phone": "555-0100",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(email="invalid@example.com").exists())

    def test_invitation_accepts_exactly_seven_digits_for_dni(self):
        response = self.client.post(
            "/users/invite/",
            {
                "role": User.Role.ADMINISTRATOR,
                "identity_document_type": "DNI",
                "first_name": "Dni",
                "last_name": "Test",
                "dni_or_itin": "1234567",
                "email": "dni@example.com",
                "phone": "2025550123",
            },
        )
        self.assertRedirects(response, "/users/invite/")

    def test_master_can_assign_client_to_pending_administrator(self):
        administrator = User.objects.create_user(
            email="pending-admin@example.com", first_name="Pending", last_name="Admin",
            role=User.Role.ADMINISTRATOR, is_active=False
        )
        response = self.client.post(
            "/users/invite/",
            {
                "role": User.Role.CLIENT,
                "identity_document_type": "ITIN",
                "client_type": User.ClientType.NATURAL_PERSON,
                "first_name": "Client",
                "last_name": "Test",
                "dni_or_itin": "987654321",
                "email": "client@example.com",
                "phone": "+1 202 555 0101",
                "assigned_administrator": administrator.pk,
            },
        )
        self.assertRedirects(response, "/users/invite/")
        client = User.objects.get(email="client@example.com")
        self.assertEqual(client.assigned_administrator, administrator)
        self.assertTrue(ClientAccount.objects.filter(client=client, account_type=User.ClientType.NATURAL_PERSON).exists())

    def test_existing_client_gets_second_account_without_duplicate_identity(self):
        administrator = User.objects.create_user(
            email="administrator@example.com", first_name="Admin", last_name="Test",
            role=User.Role.ADMINISTRATOR, is_active=True, dni_or_itin="111111111", phone="+12025550999",
        )
        client = User.objects.create_user(
            email="same-client@example.com", first_name="Same", last_name="Client",
            role=User.Role.CLIENT, client_type=User.ClientType.NATURAL_PERSON,
            assigned_administrator=administrator, dni_or_itin="222222222", phone="+12025550888",
        )
        ClientAccount.objects.create(
            client=client, account_type=ClientAccount.AccountType.PERSONAL,
            assigned_administrator=administrator, created_by=self.master,
        )
        response = self.client.post(
            "/users/invite/",
            {
                "role": User.Role.CLIENT,
                "identity_document_type": "ITIN",
                "client_type": User.ClientType.COMPANY,
                "first_name": "Same",
                "last_name": "Client",
                "dni_or_itin": "222222222",
                "email": "same-client@example.com",
                "phone": "+1 202 555 0888",
                "assigned_administrator": administrator.pk,
            },
        )
        self.assertRedirects(response, "/users/invite/")
        self.assertEqual(User.objects.filter(email="same-client@example.com").count(), 1)
        self.assertTrue(ClientAccount.objects.filter(client=client, account_type=ClientAccount.AccountType.BUSINESS).exists())
        self.assertTrue(AuditLog.objects.filter(action="CLIENT_ACCOUNT_ADDED").exists())

    def test_existing_client_cannot_add_account_when_identity_data_differs(self):
        administrator = User.objects.create_user(
            email="administrator@example.com", first_name="Admin", last_name="Test",
            role=User.Role.ADMINISTRATOR, is_active=True, dni_or_itin="111111111", phone="+12025550999",
        )
        client = User.objects.create_user(
            email="same-client@example.com", first_name="Same", last_name="Client",
            role=User.Role.CLIENT, client_type=User.ClientType.NATURAL_PERSON,
            assigned_administrator=administrator, dni_or_itin="222222222", phone="+12025550888",
        )
        ClientAccount.objects.create(client=client, account_type=ClientAccount.AccountType.PERSONAL)
        response = self.client.post(
            "/users/invite/",
            {
                "role": User.Role.CLIENT,
                "identity_document_type": "ITIN",
                "client_type": User.ClientType.COMPANY,
                "first_name": "Same",
                "last_name": "Client",
                "dni_or_itin": "222222222",
                "email": "same-client@example.com",
                "phone": "+1 202 555 0777",
                "assigned_administrator": administrator.pk,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(ClientAccount.objects.filter(client=client, account_type=ClientAccount.AccountType.BUSINESS).exists())
