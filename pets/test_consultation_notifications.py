import json
from unittest.mock import Mock, patch

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import PushDevice, UserProfile
from accounts.push_notifications import send_push_to_user
from pets.models import Consultation, Pet
from pets.views import _complete_consultation_from_session


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    EMAIL_HOST='smtp.test.invalid',
    EMAIL_PORT=587,
    EMAIL_USE_TLS=True,
    EMAIL_USE_SSL=False,
    EMAIL_HOST_USER='petbeacon@test.invalid',
    EMAIL_HOST_PASSWORD='test-only-password',
    DEFAULT_FROM_EMAIL='PetBeacon <petbeacon@test.invalid>',
    APP_BASE_URL='https://petbeacon.test',
    FCM_PROJECT_ID='',
    FCM_SERVICE_ACCOUNT_JSON='',
    FCM_SERVICE_ACCOUNT_FILE='',
)
class ConsultationVetNotificationTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            'consultation-owner', email='owner@example.test', password='test-password-123'
        )
        self.vet = User.objects.create_user(
            'consultation-vet', email='vet@example.test', password='test-password-123'
        )
        UserProfile.objects.filter(user=self.vet).update(role=UserProfile.ROLE_VET)
        self.pet = Pet.objects.create(owner=self.owner, name='Milo', species='dog')
        self.consultation = Consultation.objects.create(
            owner=self.owner,
            veterinarian=self.vet,
            pet=self.pet,
            subject='Skin rash',
            initial_message='Itchy since yesterday',
            status=Consultation.STATUS_PENDING_PAYMENT,
            payment_status=Consultation.PAYMENT_PENDING,
            stripe_session_id='cs_test_petbeacon_1',
        )

    def session(self, payment_status='paid'):
        return {
            'id': self.consultation.stripe_session_id,
            'payment_status': payment_status,
            'metadata': {'consultation_id': str(self.consultation.pk)},
        }

    def test_paid_consultation_notifies_the_vet_by_email_and_push_once(self):
        PushDevice.objects.create(user=self.vet, token='vet-device-token')

        with patch('pets.views.send_push_to_user', return_value=1) as push:
            _complete_consultation_from_session(self.session())
            _complete_consultation_from_session(self.session())

        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ['vet@example.test'])
        self.assertIn('Skin rash', message.subject)
        self.assertEqual(len(message.alternatives), 1)
        self.assertEqual(message.alternatives[0][1], 'text/html')
        self.assertIn('Milo', message.body)
        self.assertIn('consultation-owner', message.body)

        push.assert_called_once()
        args, kwargs = push.call_args
        self.assertEqual(args[0], self.vet)
        self.assertEqual(args[1], 'Нова заявка за консултация')
        self.assertIn('Milo', args[2])
        self.assertIn('Skin rash', args[2])
        self.assertTrue(kwargs['url'].endswith(reverse(
            'pets:consultation_detail', kwargs={'pk': self.consultation.pk}
        )))
        self.assertEqual(kwargs['data']['type'], 'consultation_request')

        self.consultation.refresh_from_db()
        self.assertIsNotNone(self.consultation.vet_email_sent_at)
        self.assertIsNotNone(self.consultation.vet_push_sent_at)

    def test_pending_payment_does_not_notify_the_vet(self):
        with patch('pets.views.send_push_to_user', return_value=1) as push:
            _complete_consultation_from_session(self.session(payment_status='unpaid'))

        self.assertEqual(mail.outbox, [])
        push.assert_not_called()
        self.consultation.refresh_from_db()
        self.assertEqual(self.consultation.status, Consultation.STATUS_PENDING_PAYMENT)
        self.assertIsNone(self.consultation.vet_email_sent_at)
        self.assertIsNone(self.consultation.vet_push_sent_at)

    def test_comped_consultation_also_notifies_the_vet(self):
        with patch('pets.views.send_push_to_user', return_value=1):
            _complete_consultation_from_session(self.session(payment_status='no_payment_required'))

        self.consultation.refresh_from_db()
        self.assertEqual(self.consultation.payment_status, Consultation.PAYMENT_COMPED)
        self.assertEqual(len(mail.outbox), 1)

    def test_email_failure_does_not_block_the_push(self):
        with patch(
            'pets.views.send_consultation_request_notification',
            side_effect=RuntimeError('smtp down'),
        ), patch('pets.views.send_push_to_user', return_value=1) as push:
            _complete_consultation_from_session(self.session())

        push.assert_called_once()
        self.consultation.refresh_from_db()
        self.assertIsNone(self.consultation.vet_email_sent_at)
        self.assertIsNotNone(self.consultation.vet_push_sent_at)

    def test_vet_without_email_still_gets_a_push(self):
        self.vet.email = ''
        self.vet.save(update_fields=['email'])

        with patch('pets.views.send_push_to_user', return_value=1) as push:
            _complete_consultation_from_session(self.session())

        push.assert_called_once()
        self.assertEqual(mail.outbox, [])


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class PushRegistrationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('push-user', password='test-password-123')
        self.url = reverse('pets:mobile_push_register')

    def post(self, payload):
        return self.client.post(
            self.url, data=json.dumps(payload), content_type='application/json'
        )

    def test_requires_authentication(self):
        response = self.post({'token': 'abc'})
        self.assertEqual(response.status_code, 302)
        self.assertIn('/auth/login/', response.url)
        self.assertFalse(PushDevice.objects.exists())

    def test_stores_the_token_for_the_signed_in_user(self):
        self.client.force_login(self.user)

        response = self.post({'token': 'fcm-token-1', 'platform': 'android'})

        self.assertEqual(response.status_code, 200)
        device = PushDevice.objects.get(token='fcm-token-1')
        self.assertEqual(device.user, self.user)
        self.assertEqual(device.platform, PushDevice.PLATFORM_ANDROID)

    def test_reassigns_an_existing_token_to_the_new_account(self):
        other = User.objects.create_user('previous-owner', password='test-password-123')
        PushDevice.objects.create(user=other, token='shared-token')
        self.client.force_login(self.user)

        self.post({'token': 'shared-token'})

        device = PushDevice.objects.get(token='shared-token')
        self.assertEqual(device.user, self.user)
        self.assertEqual(PushDevice.objects.count(), 1)

    def test_rejects_blank_tokens(self):
        self.client.force_login(self.user)

        response = self.post({'token': '   '})

        self.assertEqual(response.status_code, 400)
        self.assertFalse(PushDevice.objects.exists())


@override_settings(
    FCM_PROJECT_ID='demo-project',
    FCM_SERVICE_ACCOUNT_JSON='',
    FCM_SERVICE_ACCOUNT_FILE='',
)
class PushDeliveryTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('push-target', password='test-password-123')

    def test_sends_a_data_only_message_per_device(self):
        PushDevice.objects.create(user=self.user, token='token-a')
        PushDevice.objects.create(user=self.user, token='token-b')
        response = Mock(status_code=200)

        with patch('accounts.push_notifications.is_configured', return_value=True), \
                patch('accounts.push_notifications._access_token', return_value='ya29.test'), \
                patch('accounts.push_notifications.requests.post', return_value=response) as post:
            sent = send_push_to_user(
                self.user, 'Title', 'Body', url='https://petbeacon.test/x'
            )

        self.assertEqual(sent, 2)
        self.assertEqual(post.call_count, 2)
        body = json.loads(post.call_args.kwargs['data'])['message']
        self.assertEqual(body['data']['title'], 'Title')
        self.assertEqual(body['data']['body'], 'Body')
        self.assertEqual(body['data']['url'], 'https://petbeacon.test/x')
        self.assertNotIn('notification', body)
        self.assertEqual(body['android']['priority'], 'high')

    def test_prunes_tokens_that_firebase_reports_as_unregistered(self):
        PushDevice.objects.create(user=self.user, token='dead-token')
        response = Mock(status_code=404)
        response.json.return_value = {'error': {'status': 'UNREGISTERED'}}

        with patch('accounts.push_notifications.is_configured', return_value=True), \
                patch('accounts.push_notifications._access_token', return_value='ya29.test'), \
                patch('accounts.push_notifications.requests.post', return_value=response):
            sent = send_push_to_user(self.user, 'Title', 'Body')

        self.assertEqual(sent, 0)
        self.assertFalse(PushDevice.objects.filter(token='dead-token').exists())

    def test_no_request_is_made_when_firebase_is_not_configured(self):
        PushDevice.objects.create(user=self.user, token='token-a')

        with patch('accounts.push_notifications.requests.post') as post:
            sent = send_push_to_user(self.user, 'Title', 'Body')

        self.assertEqual(sent, 0)
        post.assert_not_called()

    def test_user_without_devices_sends_nothing(self):
        with patch('accounts.push_notifications.is_configured', return_value=True):
            self.assertEqual(send_push_to_user(self.user, 'Title', 'Body'), 0)
