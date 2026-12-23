from django.contrib.auth.backends import ModelBackend
from django.db.models import Q
from accounts.models import CustomUser


class EmailOrUsernameBackend(ModelBackend):
    """
    Custom authentication backend that allows logging in using either
    the username or the email address.
    """
    def authenticate(self, request, username=None, password=None, **kwargs):
        # Support both 'username' and 'email' keyword arguments
        if username is None:
            username = kwargs.get('email')
        if username is None:
            username = kwargs.get('username')
        if not username or not password:
            return None

        # Normalize to string and strip whitespace
        username = str(username).strip()

        try:
            user = CustomUser.objects.get(
                Q(username__iexact=username) | Q(email__iexact=username)
            )
        except CustomUser.DoesNotExist:
            # Run the default password hasher once to reduce timing attacks
            CustomUser().set_password(password)
            return None
        except CustomUser.MultipleObjectsReturned:
            user = CustomUser.objects.filter(
                Q(username__iexact=username) | Q(email__iexact=username)
            ).order_by('id').first()

        if user and user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None

    def get_user(self, user_id):
        try:
            return CustomUser.objects.get(pk=user_id)
        except CustomUser.DoesNotExist:
            return None
