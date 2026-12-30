from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import get_profile


class AccountTests(TestCase):
    def test_register_logs_in_and_shows_home(self):
        response = self.client.post(
            reverse("register"),
            {
                "username": "wezi",
                "password1": "a-long-passphrase-42",
                "password2": "a-long-passphrase-42",
            },
            follow=True,
        )
        self.assertContains(response, "Welcome, wezi!")

    def test_private_pages_require_login(self):
        for name in (
            "dashboard",
            "account_settings",
            "client_list",
            "invoice_list",
            "quote_list",
        ):
            with self.subTest(page=name):
                url = reverse(name)
                self.assertRedirects(
                    self.client.get(url), f"{reverse('login')}?next={url}"
                )

    def test_every_menu_page_loads_when_logged_in(self):
        self.client.force_login(User.objects.create_user("wezi"))
        for name in (
            "home",
            "dashboard",
            "account_settings",
            "client_list",
            "client_create",
            "invoice_list",
            "invoice_create",
            "quote_list",
            "quote_create",
        ):
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)

    def test_settings_save_profile_and_user_details(self):
        user = User.objects.create_user("wezi")
        self.client.force_login(user)
        response = self.client.post(
            reverse("account_settings"),
            {
                "first_name": "Wezi",
                "last_name": "Z",
                "email": "me@example.com",
                "default_currency": "ZMW",
            },
        )
        self.assertRedirects(response, reverse("account_settings"))
        user.refresh_from_db()
        self.assertEqual(user.get_full_name(), "Wezi Z")
        self.assertEqual(user.email, "me@example.com")
        self.assertEqual(get_profile(user).default_currency, "ZMW")
        for page in ("invoice_create", "quote_create"):
            form = self.client.get(reverse(page)).context["form"]
            self.assertEqual(form.initial["currency"], "ZMW")
