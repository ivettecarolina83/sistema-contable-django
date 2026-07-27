from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import redirect, render

from apps.accounts.forms import InitialMasterForm, SignInForm, UserInvitationForm
from apps.accounts.models import AuditLog, User
from apps.accounts.policy import ROLE_RULES
from apps.accounts.services.activation import (
    activate_user_from_token,
    generate_activation_token,
    send_activation_email,
)


def _is_master(user):
    return user.is_authenticated and user.role == User.Role.MASTER


def login_preview(request):
    """Real email-and-password sign-in for the first module."""
    if request.user.is_authenticated:
        return redirect("accounts:dashboard_preview")

    form = SignInForm(request, request.POST or None)
    if request.method == "POST" and form.is_valid():
        login(request, form.get_user())
        return redirect("accounts:dashboard_preview")
    return render(
        request,
        "accounts/login_preview.html",
        {"form": form, "can_create_initial_master": not User.objects.filter(role=User.Role.MASTER).exists()},
    )


def create_initial_master(request):
    """Bootstrap the first Master exactly once; later Masters are invited by a Master."""
    if User.objects.filter(role=User.Role.MASTER).exists():
        raise Http404("The first Master has already been created.")

    form = InitialMasterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        AuditLog.objects.create(
            user=user,
            action="INITIAL_MASTER_CREATED",
            model_name="User",
            object_id=str(user.pk),
            description="Initial Master account created through the secure local setup screen.",
        )
        login(request, user)
        return redirect("accounts:dashboard_preview")
    return render(request, "accounts/create_initial_master.html", {"form": form})


@login_required
@user_passes_test(_is_master)
def dashboard_preview(request):
    """Master-only preview for the first module's user-access rules."""
    return render(request, "accounts/dashboard_preview.html", {"role_rules": ROLE_RULES.values()})


@login_required
@user_passes_test(_is_master)
def invite_user(request):
    """Create an inactive Administrator or Client and issue its activation link."""
    form = UserInvitationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user, invitation_created, account = form.save(invited_by=request.user)
        if not invitation_created:
            AuditLog.objects.create(
                user=request.user,
                action="CLIENT_ACCOUNT_ADDED",
                model_name="ClientAccount",
                object_id=str(account.pk),
                description=f"{account.get_account_type_display()} account added for existing client {user.email}.",
            )
            messages.success(request, f"{account.get_account_type_display()} account added to the existing client. No duplicate user was created.")
            return redirect("accounts:invite_user")
        AuditLog.objects.create(
            user=request.user,
            action="USER_INVITED",
            model_name="User",
            object_id=str(user.pk),
            description=f"{user.get_role_display()} invitation created for {user.email}.",
        )
        _, raw_token = generate_activation_token(user, issued_by=request.user)
        send_activation_email(user, raw_token, request=request)
        messages.success(request, f"Invitation created for {user.email}. The activation link expires in 24 hours.")
        return redirect("accounts:invite_user")
    return render(request, "accounts/invite_user.html", {"form": form})


def sign_out(request):
    logout(request)
    return redirect("accounts:login_preview")


def activate_account(request, token):
    """Allow an invited person to set their password from a 24-hour link."""
    if request.method == "POST":
        password = request.POST.get("password", "")
        confirmation = request.POST.get("password_confirmation", "")
        if password != confirmation:
            messages.error(request, "Passwords do not match.")
        else:
            try:
                validate_password(password)
            except ValidationError as error:
                messages.error(request, " ".join(error.messages))
            else:
                token_obj = activate_user_from_token(token, password)
                if token_obj:
                    messages.success(request, "Your account is active. You can now sign in.")
                    return redirect("accounts:login_preview")
                messages.error(request, "This activation link is invalid, expired, or has already been used.")
    return render(request, "accounts/activate_account.html", {"token": token})
