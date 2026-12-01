from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings

from accounts.email_notifications import (
    send_account_change_notification,
    send_login_notification,
)


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    DEFAULT_FROM_EMAIL='PetBeacon <petbeacon@test.invalid>',
    APP_BASE_URL='https://petbeacon.test',
)
class EmailDateFormattingTests(TestCase):
    """Dates must be rendered through django.utils.formats.date_format.

    Using django.utils.dateformat.format with the *name* of a format renders the
    literal string, e.g. "DATETIME_FORMAT" -> "TuePMEETDecemberEEt0Dec...".
    """

    def setUp(self):
        self.user = User.objects.create_user(
            'format-owner', email='owner@example.test', password='test-password-123'
        )

    def assert_renders_a_real_date(self, message):
        rendered = message.body + ''.join(text for text, _mime in message.alternatives)
        self.assertNotIn('DATETIME_FORMAT', rendered)
        self.assertNotIn('DATE_FORMAT', rendered)
        self.assertRegex(rendered, r'\b20\d{2}\b')

    def test_login_notification_renders_a_real_date(self):
        self.assertTrue(send_login_notification(self.user, 'en'))

        self.assertEqual(len(mail.outbox), 1)
        self.assert_renders_a_real_date(mail.outbox[0])

    def test_account_change_notification_renders_a_real_date(self):
        self.assertTrue(send_account_change_notification(self.user, language='bg'))

        self.assertEqual(len(mail.outbox), 1)
        self.assert_renders_a_real_date(mail.outbox[0])
