"""
Log in with an EMAIL (or a username).

Django's built-in User logs in with a "username". Shoppers prefer their
email, so this "authentication backend" also finds the user by email.
The admin account you made with createsuperuser can still use its username.
"""
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.db.models import Q


class EmailOrUsernameBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        if not username or not password:
            return None
        User = get_user_model()
        # iexact = equal, ignoring upper/lower case ("Yassir@Mail.com" == "yassir@mail.com")
        users = list(User.objects.filter(Q(email__iexact=username) | Q(username__iexact=username)).order_by('id'))
        hashed = False
        for user in users:
            if user.has_usable_password():
                hashed = True
                if user.check_password(password) and self.user_can_authenticate(user):
                    return user
        if not hashed:
            # Run the password hasher once anyway, so a wrong email takes as long
            # as a wrong password (attackers can't guess which emails exist by timing)
            User().set_password(password)
        return None
