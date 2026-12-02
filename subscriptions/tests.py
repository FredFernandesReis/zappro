import json
from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import CaktoWebhookLog


class CaktoWebhookSecurityTests(TestCase):
    @override_settings(CAKTO_WEBHOOK_SECRET="test-webhook-secret-value")
    def test_valid_webhook_does_not_store_secret(self):
        secret = "test-webhook-secret-value"
        response = self.client.post(
            reverse("subscriptions:cakto_webhook"),
            data=json.dumps({"event": "unhandled", "secret": secret}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        log = CaktoWebhookLog.objects.get()
        self.assertNotIn(secret, str(log.payload))
        self.assertNotIn(secret[-6:], str(log.payload))

    @override_settings(CAKTO_WEBHOOK_SECRET="test-webhook-secret-value")
    def test_invalid_webhook_does_not_log_secret(self):
        secret = "wrong-webhook-secret-value"
        with self.assertLogs("subscriptions.views", level="WARNING") as captured:
            response = self.client.post(
                reverse("subscriptions:cakto_webhook"),
                data=json.dumps({"event": "unhandled", "secret": secret}),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 401)
        log = CaktoWebhookLog.objects.get()
        self.assertNotIn(secret, str(log.payload))
        self.assertNotIn(secret[-6:], str(log.payload))
        self.assertNotIn(secret, "\n".join(captured.output))


class SetupPlanosSecurityTests(TestCase):
    def test_setup_does_not_create_default_admin(self):
        output = StringIO()

        call_command("setup_planos", stdout=output)

        self.assertFalse(User.objects.filter(username="admin").exists())
        self.assertNotIn("Superusuário criado", output.getvalue())
