from datetime import date

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from invoices.models import Invoice

from .models import Client


class ClientTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("owner")
        self.customer = Client.objects.create(owner=self.user, name="Acme")
        self.client.force_login(self.user)

    def test_create_sets_owner(self):
        self.client.post(reverse("client_create"), {"name": "Globex"})
        self.assertEqual(Client.objects.get(name="Globex").owner, self.user)

    def test_edit_and_delete(self):
        self.client.post(
            reverse("client_update", args=[self.customer.pk]), {"name": "Acme Ltd"}
        )
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.name, "Acme Ltd")
        self.client.post(reverse("client_delete", args=[self.customer.pk]))
        self.assertFalse(Client.objects.exists())

    def test_client_with_invoices_is_not_deleted(self):
        Invoice.objects.create(
            owner=self.user,
            client=self.customer,
            number="INV-0001",
            issue_date=date.today(),
            due_date=date.today(),
        )
        response = self.client.post(
            reverse("client_delete", args=[self.customer.pk]), follow=True
        )
        self.assertContains(response, "This client has invoices or quotes")
        self.assertTrue(Client.objects.filter(pk=self.customer.pk).exists())

    def test_other_users_cannot_see_or_change_client(self):
        self.client.force_login(User.objects.create_user("other"))
        self.assertNotContains(self.client.get(reverse("client_list")), "Acme")
        for name in ("client_update", "client_delete"):
            with self.subTest(page=name):
                url = reverse(name, args=[self.customer.pk])
                self.assertEqual(self.client.post(url, {"name": "x"}).status_code, 404)
