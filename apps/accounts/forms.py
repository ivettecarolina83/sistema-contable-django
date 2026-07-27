import re

from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from apps.accounts.models import ClientAccount, User


class SignInForm(forms.Form):
    email = forms.EmailField()
    password = forms.CharField(widget=forms.PasswordInput)

    def __init__(self, request=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.request = request
        self.user_cache = None

    def clean(self):
        cleaned_data = super().clean()
        email = cleaned_data.get("email")
        password = cleaned_data.get("password")
        if email and password:
            self.user_cache = authenticate(self.request, username=email, password=password)
            if self.user_cache is None:
                raise forms.ValidationError("Invalid email or password.")
            if self.user_cache.is_blocked or self.user_cache.is_archived:
                raise forms.ValidationError("This account is unavailable. Contact a Master user.")
        return cleaned_data

    def get_user(self):
        return self.user_cache


class InitialMasterForm(forms.Form):
    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150)
    email = forms.EmailField()
    password = forms.CharField(widget=forms.PasswordInput)
    password_confirmation = forms.CharField(widget=forms.PasswordInput)

    def clean_email(self):
        email = User.objects.normalize_email(self.cleaned_data["email"])
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get("password")
        confirmation = cleaned_data.get("password_confirmation")
        if password and confirmation and password != confirmation:
            self.add_error("password_confirmation", "Passwords do not match.")
        if password:
            try:
                validate_password(password)
            except ValidationError as error:
                self.add_error("password", error)
        return cleaned_data

    def save(self):
        return User.objects.create_user(
            email=self.cleaned_data["email"],
            password=self.cleaned_data["password"],
            first_name=self.cleaned_data["first_name"],
            last_name=self.cleaned_data["last_name"],
            role=User.Role.MASTER,
            is_active=True,
            is_staff=True,
        )


class UserInvitationForm(forms.Form):
    """Master-only form for inviting an Administrator or a Client."""

    role = forms.ChoiceField(
        choices=[
            (User.Role.ADMINISTRATOR, "Administrator"),
            (User.Role.CLIENT, "Client"),
        ]
    )
    identity_document_type = forms.ChoiceField(
        choices=[("DNI", "DNI"), ("ITIN", "ITIN")],
        initial="DNI",
        widget=forms.RadioSelect,
    )
    client_type = forms.ChoiceField(
        choices=[("", "Select account type"), *User.ClientType.choices], required=False
    )
    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150)
    dni_or_itin = forms.CharField(max_length=11, min_length=7)
    email = forms.EmailField()
    phone = forms.CharField(max_length=18)
    assigned_administrator = forms.ModelChoiceField(
        queryset=User.objects.none(), required=False, empty_label="Select an administrator"
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.existing_client = None
        # A Master may assign a client while its Administrator is still pending
        # activation. This lets an onboarding batch be prepared in one step.
        self.fields["assigned_administrator"].queryset = User.objects.filter(
            role=User.Role.ADMINISTRATOR, is_blocked=False, is_archived=False
        ).order_by("first_name", "last_name")

    def clean_email(self):
        email = User.objects.normalize_email(self.cleaned_data["email"])
        return email

    def clean_phone(self):
        """Accept common U.S. formats, then store one consistent E.164-style value."""
        phone = self.cleaned_data["phone"].strip()
        digits = re.sub(r"\D", "", phone)
        if len(digits) == 10:
            return f"+1{digits}"
        if len(digits) == 11 and digits.startswith("1"):
            return f"+{digits}"
        raise forms.ValidationError(
            "Enter a valid U.S. phone number: 10 digits, or +1 followed by 10 digits."
        )

    def clean(self):
        cleaned_data = super().clean()
        identifier = re.sub(r"[\s-]", "", cleaned_data.get("dni_or_itin", ""))
        document_type = cleaned_data.get("identity_document_type")
        required_length = 7 if document_type == "DNI" else 9
        if document_type and (not identifier.isdigit() or len(identifier) != required_length):
            self.add_error(
                "dni_or_itin",
                f"{document_type} must contain exactly {required_length} digits.",
            )
        else:
            cleaned_data["dni_or_itin"] = identifier
        role = cleaned_data.get("role")
        email = cleaned_data.get("email")
        phone = cleaned_data.get("phone")
        identifier = cleaned_data.get("dni_or_itin")
        email_user = User.objects.filter(email__iexact=email).first() if email else None
        phone_user = User.objects.filter(phone=phone).first() if phone else None
        identifier_user = User.objects.filter(dni_or_itin=identifier).first() if identifier else None
        matches = [user for user in (email_user, phone_user, identifier_user) if user]
        matched_ids = {user.pk for user in matches}
        if matched_ids:
            if len(matched_ids) == 1:
                matched_user = matches[0]
                matches_existing_identity = (
                    email_user == matched_user
                    and phone_user == matched_user
                    and identifier_user == matched_user
                )
                if role == User.Role.CLIENT and matched_user.role == User.Role.CLIENT and matches_existing_identity:
                    self.existing_client = matched_user
                    if ClientAccount.objects.filter(client=matched_user, account_type=cleaned_data.get("client_type")).exists():
                        self.add_error("client_type", "This client already has that accounting account.")
                else:
                    self.add_error(
                        "email",
                        "To add an account to an existing client, email, phone, and identification document must all match the current profile.",
                    )
                    if phone_user != matched_user:
                        self.add_error("phone", "This phone does not match the existing client profile.")
                    if identifier_user != matched_user:
                        self.add_error("dni_or_itin", "This identification document does not match the existing client profile.")
            else:
                self.add_error("email", "The email, phone, and identification document must belong to the same person.")
                self.add_error("phone", "This phone is already registered to another user.")
                self.add_error("dni_or_itin", "This identification document is already registered to another user.")
        assigned_administrator = cleaned_data.get("assigned_administrator")
        if role == User.Role.CLIENT and not assigned_administrator:
            self.add_error("assigned_administrator", "Select the administrator responsible for this client.")
        if role == User.Role.CLIENT and not cleaned_data.get("client_type"):
            self.add_error("client_type", "Select whether this is a personal or business account.")
        if role == User.Role.ADMINISTRATOR:
            cleaned_data["assigned_administrator"] = None
            cleaned_data["client_type"] = ""
        return cleaned_data

    def save(self, invited_by: User):
        if self.existing_client:
            account = ClientAccount.objects.create(
                client=self.existing_client,
                account_type=self.cleaned_data["client_type"],
                assigned_administrator=self.cleaned_data["assigned_administrator"],
                created_by=invited_by,
            )
            return self.existing_client, False, account
        user = User(
            email=self.cleaned_data["email"],
            first_name=self.cleaned_data["first_name"],
            last_name=self.cleaned_data["last_name"],
            dni_or_itin=self.cleaned_data["dni_or_itin"],
            phone=self.cleaned_data["phone"],
            role=self.cleaned_data["role"],
            client_type=self.cleaned_data["client_type"],
            assigned_administrator=self.cleaned_data["assigned_administrator"],
            created_by=invited_by,
            updated_by=invited_by,
            is_active=False,
        )
        user.set_unusable_password()
        user.full_clean()
        user.save()
        account = None
        if user.role == User.Role.CLIENT:
            account = ClientAccount.objects.create(
                client=user,
                account_type=user.client_type,
                assigned_administrator=user.assigned_administrator,
                created_by=invited_by,
            )
        return user, True, account
