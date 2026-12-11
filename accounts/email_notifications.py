import logging
from urllib.parse import urlencode, urljoin

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.core.signing import TimestampSigner
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import gettext as _, override


logger = logging.getLogger(__name__)
_VERIFICATION_SALT = 'petbeacon.accounts.email-verification'


def _language(language):
    return language if language in {'bg', 'en'} else settings.LANGUAGE_CODE


def _send_branded_email(recipient, subject, template_name, context, language='bg'):
    if not recipient:
        return False

    context = {**context, 'site_url': settings.APP_BASE_URL}
    try:
        with override(_language(language)):
            text_body = render_to_string(f'emails/{template_name}.txt', context)
            html_body = render_to_string(f'emails/{template_name}.html', context)
            message = EmailMultiAlternatives(
                subject=subject,
                body=text_body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=[recipient],
            )
            message.attach_alternative(html_body, 'text/html')
            message.send(fail_silently=False)
        return True
    except Exception as error:
        logger.warning(
            'PetBeacon email notification failed (%s).', type(error).__name__
        )
        return False


def send_email_verification(user, language='bg'):
    signer = TimestampSigner(salt=_VERIFICATION_SALT)
    token = signer.sign_object({'user_id': user.pk, 'email': user.email})
    path = reverse('accounts:verify_email')
    query = urlencode({'token': token})
    verify_url = urljoin(f'{settings.APP_BASE_URL}/', f'{path.lstrip("/")}?{query}')
    with override(_language(language)):
        subject = _('Verify your PetBeacon email address')
    return _send_branded_email(
        user.email,
        subject,
        'email_verification',
        {'user': user, 'verify_url': verify_url},
        language,
    )


def verify_email_token(token):
    signer = TimestampSigner(salt=_VERIFICATION_SALT)
    payload = signer.unsign_object(
        token, max_age=getattr(settings, 'EMAIL_VERIFICATION_MAX_AGE', 86400)
    )
    from django.contrib.auth import get_user_model
    User = get_user_model()
    return User.objects.get(pk=payload['user_id'], email=payload['email'])


def send_login_notification(user, language='bg'):
    with override(_language(language)):
        subject = _('New sign-in to your PetBeacon account')
        login_time = date_format(timezone.localtime(), 'DATETIME_FORMAT')
    return _send_branded_email(
        user.email,
        subject,
        'account_login_notification',
        {'user': user, 'login_time': login_time},
        language,
    )


_ACCOUNT_CHANGE_FIELDS = (
    'username',
    'first_name',
    'last_name',
    'email',
    'phone',
    'city',
    'role',
    'is_active',
    'is_staff',
    'is_superuser',
)


def account_snapshot(user, profile=None):
    """Collect the account values shown in change-notification emails."""
    snapshot = {
        'username': user.username,
        'first_name': user.first_name,
        'last_name': user.last_name,
        'email': user.email,
        'is_active': user.is_active,
        'is_staff': user.is_staff,
        'is_superuser': user.is_superuser,
    }
    if profile is not None:
        snapshot.update({
            'phone': profile.phone,
            'city': profile.city,
            'role': profile.role,
        })
    return snapshot


def build_account_changes(before, after):
    """Return ``(field, old_value, new_value)`` for every changed account field."""
    changes = []
    for field in _ACCOUNT_CHANGE_FIELDS:
        if field not in before or field not in after:
            continue
        old_value = _normalise_account_value(before[field])
        new_value = _normalise_account_value(after[field])
        if old_value != new_value:
            changes.append((field, old_value, new_value))
    return changes


def _normalise_account_value(value):
    if isinstance(value, str):
        return value.strip()
    return value


def _account_field_label(field):
    labels = {
        'username': _('Потребителско име'),
        'first_name': _('Име'),
        'last_name': _('Фамилия'),
        'email': _('Имейл адрес'),
        'phone': _('Телефон'),
        'city': _('Град'),
        'role': _('Роля'),
        'is_active': _('Активен профил'),
        'is_staff': _('Достъп до администрация'),
        'is_superuser': _('Суперадминистратор'),
    }
    return labels.get(field, field)


def _format_account_value(field, value):
    if isinstance(value, bool):
        return _('Да') if value else _('Не')
    if field == 'role':
        return {
            'owner': _('Стопанин'),
            'vet': _('Ветеринар'),
        }.get(value, value or _('Не е зададено'))
    text = '' if value is None else str(value).strip()
    return text or _('Не е зададено')


def send_account_change_notification(user, recipient=None, language='bg', changes=None):
    with override(_language(language)):
        subject = _('PetBeacon account information was updated')
        changed_at = date_format(timezone.localtime(), 'DATETIME_FORMAT')
        rendered_changes = [
            {
                'label': _account_field_label(field),
                'old': _format_account_value(field, old_value),
                'new': _format_account_value(field, new_value),
            }
            for field, old_value, new_value in (changes or [])
        ]
    return _send_branded_email(
        recipient if recipient is not None else user.email,
        subject,
        'account_change_notification',
        {
            'user': user,
            'changed_at': changed_at,
            'changes': rendered_changes,
        },
        language,
    )


def send_consultation_request_notification(consultation, language='bg'):
    """Tell a veterinarian that a paid consultation request is waiting for them."""
    veterinarian = consultation.veterinarian
    recipient = getattr(veterinarian, 'email', '')
    if not recipient:
        return False

    owner = consultation.owner
    with override(_language(language)):
        subject = _('New PetBeacon consultation request: %(subject)s') % {
            'subject': consultation.subject,
        }
        path = reverse('pets:consultation_detail', kwargs={'pk': consultation.pk})
        consultation_url = urljoin(
            f'{settings.APP_BASE_URL}/', path.lstrip('/')
        )
        requested_at = date_format(
            timezone.localtime(consultation.created_at), 'DATETIME_FORMAT'
        )
    return _send_branded_email(
        recipient,
        subject,
        'consultation_request_notification',
        {
            'consultation': consultation,
            'vet': veterinarian,
            'vet_name': veterinarian.get_full_name() or veterinarian.username,
            'owner_name': owner.get_full_name() or owner.username,
            'pet_name': consultation.pet.name,
            'requested_at': requested_at,
            'consultation_url': consultation_url,
        },
        language,
    )


