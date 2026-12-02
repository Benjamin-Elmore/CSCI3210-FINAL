from django.conf import settings
from django.core.exceptions import ValidationError


class NotDemoPasswordValidator:
    """Outside DEBUG the README's demo passwords are public knowledge, so nobody may choose one."""

    def validate(self, password, user=None):
        from core.demo import DEMO_PASSWORDS

        if not settings.DEBUG and password in DEMO_PASSWORDS:
            raise ValidationError("This password is published in the README. Choose another.", code="demo_password")

    def get_help_text(self):
        return "Your password can't be one of the published demo passwords."
