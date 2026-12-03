from django.urls import path

from apps.core.params import IdRouter

from .delegations import DelegationViewSet
from .usage import RequirePasswordChangeView, UsageView
from .users import UserViewSet
from .views import (
    AuthenticatorConfirmView,
    AuthenticatorView,
    CsrfView,
    LoginResendView,
    LoginVerifyView,
    LoginView,
    LogoutView,
    MeView,
    MfaSetupCodeView,
    PasswordView,
    SecurityTestEmailView,
    SmtpCheckView,
    SystemSettingsView,
)

router = IdRouter()
router.register("delegations", DelegationViewSet, basename="delegation")
router.register("users", UserViewSet, basename="user")

urlpatterns = [
    path("csrf/", CsrfView.as_view(), name="auth-csrf"),
    path("login/", LoginView.as_view(), name="auth-login"),
    path("login/verify/", LoginVerifyView.as_view(), name="auth-login-verify"),
    path("login/resend/", LoginResendView.as_view(), name="auth-login-resend"),
    path("settings/", SystemSettingsView.as_view(), name="auth-settings"),
    path("security/", SystemSettingsView.as_view(), name="auth-security"),  # the 1.24 name
    path("settings/test-email/", SecurityTestEmailView.as_view(), name="auth-settings-test"),
    path("settings/check-smtp/", SmtpCheckView.as_view(), name="auth-settings-check-smtp"),
    path("settings/mfa-code/", MfaSetupCodeView.as_view(), name="auth-settings-mfa-code"),
    path("authenticator/", AuthenticatorView.as_view(), name="auth-authenticator"),
    path("authenticator/confirm/", AuthenticatorConfirmView.as_view(), name="auth-authenticator-confirm"),
    path("security/test-email/", SecurityTestEmailView.as_view(), name="auth-security-test"),
    path("logout/", LogoutView.as_view(), name="auth-logout"),
    path("me/", MeView.as_view(), name="auth-me"),
    path("usage/", UsageView.as_view(), name="auth-usage"),
    path("users/require-password-change/", RequirePasswordChangeView.as_view(), name="auth-require-password-change"),
    path("password/", PasswordView.as_view(), name="auth-password"),
    *router.urls,
]
