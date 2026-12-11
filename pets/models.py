from django.db import models
from django.conf import settings
from django.contrib.auth.models import User
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.utils.translation import ngettext


class Pet(models.Model):
    # Store stable choice codes and translate labels at render time.
    SPECIES_CHOICES = [
        ('dog', gettext_lazy("Куче")),
        ('cat', gettext_lazy("Котка")),
        ('bird', gettext_lazy("Птица")),
        ('rodent', gettext_lazy("Гризач")),
        ('rabbit', gettext_lazy("Заек")),
        ('fish', gettext_lazy("Рибки / Аквариум")),
        ('reptile', gettext_lazy("Влечуго")),
        ('other', gettext_lazy("Друго")),
    ]

    GENDER_CHOICES = [
        ('male', gettext_lazy("Мъжки")),
        ('female', gettext_lazy("Женски")),
        ('unknown', gettext_lazy("Неизвестен")),
    ]

    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='pets', verbose_name=gettext_lazy("Собственик"))
    name = models.CharField(max_length=100, verbose_name=gettext_lazy("Име на любимеца"))
    species = models.CharField(max_length=20, choices=SPECIES_CHOICES, default='dog', verbose_name=gettext_lazy("Вид животно"))
    breed = models.CharField(max_length=100, blank=True, verbose_name=gettext_lazy("Порода"))
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES, default='unknown', verbose_name=gettext_lazy("Пол"))
    is_neutered = models.BooleanField(default=False, verbose_name=gettext_lazy("Кастриран / Кастрирана"))
    birth_date = models.DateField(null=True, blank=True, verbose_name=gettext_lazy("Дата на раждане"))
    approximate_age = models.CharField(
        max_length=50,
        blank=True,
        verbose_name=gettext_lazy("Приблизителна възраст"),
        help_text=gettext_lazy("Ако не знаете точната дата на раждане (напр. '2 години')"),
    )
    weight = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, verbose_name=gettext_lazy("Тегло (кг)"))
    microchip_number = models.CharField(max_length=50, blank=True, verbose_name=gettext_lazy("Номер на микрочип"))
    passport_number = models.CharField(max_length=50, blank=True, verbose_name=gettext_lazy("Номер на европейски паспорт"))
    photo = models.ImageField(upload_to='pets/', blank=True, null=True, verbose_name=gettext_lazy("Снимка"))
    food_diet = models.TextField(
        blank=True,
        verbose_name=gettext_lazy("Хранене и диета"),
        help_text=gettext_lazy("Любима храна, дневна дажба, график на хранене, забранени лакомства"),
    )
    allergies = models.TextField(
        blank=True,
        verbose_name=gettext_lazy("Алергии и непоносимости"),
        help_text=gettext_lazy("Хранителни или медикаментозни алергии"),
    )
    special_notes = models.TextField(
        blank=True,
        verbose_name=gettext_lazy("Специални бележки и характер"),
        help_text=gettext_lazy("Особености в поведението, навици, страх от гръмотевици и т.н."),
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name=gettext_lazy("Създаден на"))
    updated_at = models.DateTimeField(auto_now=True, verbose_name=gettext_lazy("Обновен на"))

    class Meta:
        verbose_name = gettext_lazy("Домашен любимец")
        verbose_name_plural = gettext_lazy("Домашни любимци")
        ordering = ['name']
        indexes = [
            models.Index(fields=['microchip_number'], name='pet_microchip_idx'),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(weight__isnull=True) | models.Q(weight__gte=0),
                name='pet_weight_non_negative',
            ),
        ]

    def __str__(self):
        return f"{self.name} ({self.get_species_display()})"

    @property
    def age_display(self):
        if not self.birth_date:
            return self.approximate_age or _("Не е посочена")

        today = timezone.localdate()
        if self.birth_date > today:
            return _("Невалидна дата")

        months = (today.year - self.birth_date.year) * 12 + today.month - self.birth_date.month
        if today.day < self.birth_date.day:
            months -= 1
        months = max(months, 0)

        years, rem_months = divmod(months, 12)
        if years and rem_months:
            return _("%(years)d г. и %(months)d мес.") % {"years": years, "months": rem_months}
        if years:
            return _("%(years)d г.") % {"years": years}
        if months:
            return _("%(months)d мес.") % {"months": months}
        days = (today - self.birth_date).days
        return ngettext("%(days)d ден", "%(days)d дни", days) % {"days": days}

    @property
    def species_icon(self):
        icons = {
            'dog': 'fa-solid fa-dog text-amber-600',
            'cat': 'fa-solid fa-cat text-indigo-600',
            'bird': 'fa-solid fa-dove text-sky-500',
            'rodent': 'fa-solid fa-otter text-amber-700',
            'rabbit': 'fa-solid fa-carrot text-orange-500',
            'fish': 'fa-solid fa-fish text-cyan-500',
            'reptile': 'fa-solid fa-dragon text-emerald-600',
            'other': 'fa-solid fa-paw text-teal-600',
        }
        return icons.get(self.species, 'fa-solid fa-paw text-teal-600')

    @property
    def photo_url(self):
        if self.photo and hasattr(self.photo, 'url'):
            return self.photo.url
        return None


class Vaccination(models.Model):
    pet = models.ForeignKey(Pet, on_delete=models.CASCADE, related_name='vaccinations', verbose_name=gettext_lazy("Любимец"))
    name = models.CharField(
        max_length=150,
        verbose_name=gettext_lazy("Име на ваксината"),
        help_text=gettext_lazy("Напр. Бяс, DHPPi, Tricat, Годишна поливалентна"),
    )
    date_administered = models.DateField(verbose_name=gettext_lazy("Дата на поставяне"))
    next_due_date = models.DateField(null=True, blank=True, verbose_name=gettext_lazy("Следваща ваксинация (краен срок)"))
    batch_number = models.CharField(max_length=100, blank=True, verbose_name=gettext_lazy("Сериен / партиден номер"))
    clinic_or_vet = models.CharField(max_length=150, blank=True, verbose_name=gettext_lazy("Клиника / Лекар"))
    notes = models.TextField(blank=True, verbose_name=gettext_lazy("Бележки / странични реакции"))
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = gettext_lazy("Ваксинация")
        verbose_name_plural = gettext_lazy("Ваксинации")
        ordering = ['-date_administered']
        indexes = [
            models.Index(fields=['next_due_date'], name='vacc_next_due_idx'),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(next_due_date__isnull=True)
                    | models.Q(next_due_date__gte=models.F('date_administered'))
                ),
                name='vacc_next_due_after_administered',
            ),
        ]

    def __str__(self):
        return f"{self.name} - {self.pet.name} ({self.date_administered})"

    @property
    def is_overdue(self):
        if not self.next_due_date:
            return False
        return self.next_due_date < timezone.localdate()

    @property
    def is_due_soon(self):
        if not self.next_due_date:
            return False
        days = (self.next_due_date - timezone.localdate()).days
        return 0 <= days <= 30

    @property
    def status(self):
        if not self.next_due_date:
            return 'completed'
        if self.is_overdue:
            return 'overdue'
        if self.is_due_soon:
            return 'due_soon'
        return 'valid'


class MedicalRecord(models.Model):
    pet = models.ForeignKey(Pet, on_delete=models.CASCADE, related_name='medical_records', verbose_name=gettext_lazy("Любимец"))
    date = models.DateField(default=timezone.localdate, verbose_name=gettext_lazy("Дата на процедурата / прегледа"))
    title = models.CharField(
        max_length=200,
        verbose_name=gettext_lazy("Причина / Диагноза / Процедура"),
        help_text=gettext_lazy("Напр. Годишен преглед, почистване на зъбен камък, гастрит"),
    )
    diagnosis = models.TextField(blank=True, verbose_name=gettext_lazy("Констатации и диагноза"))
    treatment = models.TextField(blank=True, verbose_name=gettext_lazy("Назначено лечение и процедури"))
    veterinarian = models.CharField(max_length=150, blank=True, verbose_name=gettext_lazy("Ветеринарен лекар"))
    clinic = models.CharField(max_length=150, blank=True, verbose_name=gettext_lazy("Ветеринарна клиника"))
    cost = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True, verbose_name=gettext_lazy("Стойност (лв.)"))
    notes = models.TextField(blank=True, verbose_name=gettext_lazy("Допълнителни бележки"))
    document = models.FileField(upload_to='medical_docs/', blank=True, null=True, verbose_name=gettext_lazy("Прикачен файл / резултати"))
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = gettext_lazy("Медицински запис")
        verbose_name_plural = gettext_lazy("Медицинска история")
        ordering = ['-date', '-created_at']

    def __str__(self):
        return f"{self.title} - {self.pet.name} ({self.date})"


class Medication(models.Model):
    pet = models.ForeignKey(Pet, on_delete=models.CASCADE, related_name='medications', verbose_name=gettext_lazy("Любимец"))
    name = models.CharField(
        max_length=150,
        verbose_name=gettext_lazy("Име на медикамента"),
        help_text=gettext_lazy("Напр. Антибиотик, Витамини, Капки за очи"),
    )
    dosage = models.CharField(
        max_length=100,
        verbose_name=gettext_lazy("Дозировка"),
        help_text=gettext_lazy("Напр. 1 таблетка, 2.5 мл"),
    )
    frequency = models.CharField(
        max_length=100,
        verbose_name=gettext_lazy("Честота на прием"),
        help_text=gettext_lazy("Напр. 2 пъти дневно, сутрин и вечер, на всеки 8 часа"),
    )
    start_date = models.DateField(default=timezone.localdate, verbose_name=gettext_lazy("Начална дата"))
    end_date = models.DateField(null=True, blank=True, verbose_name=gettext_lazy("Крайна дата (по избор)"))
    instructions = models.TextField(
        blank=True,
        verbose_name=gettext_lazy("Специфични указания"),
        help_text=gettext_lazy("По време на хранене, разтворено във вода и др."),
    )
    is_active = models.BooleanField(default=True, verbose_name=gettext_lazy("Активен прием в момента"))
    notes = models.TextField(blank=True, verbose_name=gettext_lazy("Бележки"))
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = gettext_lazy("Прием на лекарство")
        verbose_name_plural = gettext_lazy("Прием на лекарства")
        ordering = ['-is_active', '-start_date']
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(end_date__isnull=True)
                    | models.Q(end_date__gte=models.F('start_date'))
                ),
                name='med_end_after_start',
            ),
        ]

    def __str__(self):
        return f"{self.name} ({self.dosage}) - {self.pet.name}"


class VetVisit(models.Model):
    pet = models.ForeignKey(Pet, on_delete=models.CASCADE, related_name='vet_visits', verbose_name=gettext_lazy("Любимец"))
    visit_date = models.DateField(default=timezone.localdate, verbose_name=gettext_lazy("Дата на посещението"))
    clinic_name = models.CharField(max_length=150, verbose_name=gettext_lazy("Име на клиниката"))
    vet_name = models.CharField(max_length=150, blank=True, verbose_name=gettext_lazy("Име на лекаря"))
    phone = models.CharField(max_length=50, blank=True, verbose_name=gettext_lazy("Телефон за връзка с клиниката"))
    reason = models.CharField(
        max_length=250,
        verbose_name=gettext_lazy("Причина за посещението"),
        help_text=gettext_lazy("Профилактика, спешен преглед, контролен преглед..."),
    )
    examination_summary = models.TextField(blank=True, verbose_name=gettext_lazy("Резултати от прегледа"))
    recommendations = models.TextField(blank=True, verbose_name=gettext_lazy("Препоръки и следващи стъпки"))
    total_cost = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True, verbose_name=gettext_lazy("Стойност (лв.)"))
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = gettext_lazy("Ветеринарно посещение")
        verbose_name_plural = gettext_lazy("Ветеринарни посещения")
        ordering = ['-visit_date', '-created_at']

    def __str__(self):
        return _("%(pet)s при %(clinic)s на %(date)s") % {
            "pet": self.pet.name,
            "clinic": self.clinic_name,
            "date": self.visit_date,
        }


class Reminder(models.Model):
    TYPE_CHOICES = [
        ('vaccination', gettext_lazy("Ваксинация")),
        ('vet_visit', gettext_lazy("Ветеринарен преглед")),
        ('medication', gettext_lazy("Прием на лекарство")),
        ('deworming', gettext_lazy("Обезпаразитяване")),
        ('grooming', gettext_lazy("Груминг / Къпане")),
        ('food_refill', gettext_lazy("Покупка на храна")),
        ('other', gettext_lazy("Друго напомняне")),
    ]

    PRIORITY_CHOICES = [
        ('high', gettext_lazy("Висок приоритет")),
        ('normal', gettext_lazy("Нормален приоритет")),
        ('low', gettext_lazy("Нисък приоритет")),
    ]

    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reminders', verbose_name=gettext_lazy("Потребител"))
    pet = models.ForeignKey(Pet, on_delete=models.CASCADE, related_name='reminders', null=True, blank=True, verbose_name=gettext_lazy("Любимец"))
    reminder_type = models.CharField(max_length=30, choices=TYPE_CHOICES, default='vaccination', verbose_name=gettext_lazy("Тип напомняне"))
    title = models.CharField(max_length=200, verbose_name=gettext_lazy("Заглавие на напомнянето"))
    due_date = models.DateField(verbose_name=gettext_lazy("Крайна дата"))
    due_time = models.TimeField(null=True, blank=True, verbose_name=gettext_lazy("Час (по избор)"))
    priority = models.CharField(max_length=15, choices=PRIORITY_CHOICES, default='normal', verbose_name=gettext_lazy("Приоритет"))
    is_completed = models.BooleanField(default=False, verbose_name=gettext_lazy("Изпълнено"))
    completed_at = models.DateTimeField(null=True, blank=True, verbose_name=gettext_lazy("Дата на изпълнение"))
    notes = models.TextField(blank=True, verbose_name=gettext_lazy("Бележки / детайли"))
    email_notification_enabled = models.BooleanField(
        default=True, verbose_name=gettext_lazy("Изпрати напомняне по имейл")
    )
    email_notification_sent_at = models.DateTimeField(null=True, blank=True, editable=False)
    language = models.CharField(
        max_length=2,
        choices=[('bg', 'Български'), ('en', 'English')],
        default='bg',
        verbose_name=gettext_lazy("Език на известието"),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = gettext_lazy("Напомняне")
        verbose_name_plural = gettext_lazy("Напомняния")
        ordering = ['is_completed', 'due_date', 'due_time']
        indexes = [
            models.Index(
                fields=['owner', 'is_completed', 'due_date'],
                name='reminder_owner_status_due_idx',
            ),
        ]

    def __str__(self):
        if self.pet:
            return _("%(title)s за %(pet)s (%(date)s)") % {
                "title": self.title, "pet": self.pet.name, "date": self.due_date,
            }
        return _("%(title)s (%(date)s)") % {"title": self.title, "date": self.due_date}

    def save(self, *args, **kwargs):
        if self.pk:
            previous = type(self).objects.filter(pk=self.pk).values(
                'owner_id', 'pet_id', 'title', 'due_date', 'due_time',
                'is_completed', 'email_notification_enabled', 'language',
            ).first()
            if previous and any(previous[field] != getattr(self, field) for field in previous):
                self.email_notification_sent_at = None
                if kwargs.get('update_fields') is not None:
                    kwargs['update_fields'] = set(kwargs['update_fields']) | {'email_notification_sent_at'}
        if self.is_completed:
            if self.completed_at is None:
                self.completed_at = timezone.now()
        else:
            self.completed_at = None
        super().save(*args, **kwargs)

    @property
    def days_until_due(self):
        return (self.due_date - timezone.localdate()).days

    @property
    def is_overdue(self):
        if self.is_completed:
            return False
        return self.days_until_due < 0

    @property
    def is_today(self):
        if self.is_completed:
            return False
        return self.days_until_due == 0

    @property
    def is_due_soon(self):
        if self.is_completed:
            return False
        return 0 <= self.days_until_due <= 7

    @property
    def type_icon(self):
        icons = {
            'vaccination': 'fa-solid fa-syringe text-emerald-600',
            'vet_visit': 'fa-solid fa-stethoscope text-blue-600',
            'medication': 'fa-solid fa-pills text-purple-600',
            'deworming': 'fa-solid fa-shield-virus text-amber-600',
            'grooming': 'fa-solid fa-shower text-teal-600',
            'food_refill': 'fa-solid fa-bowl-food text-orange-600',
            'other': 'fa-solid fa-bell text-gray-600',
        }
        return icons.get(self.reminder_type, 'fa-solid fa-bell text-gray-600')


class Consultation(models.Model):
    STATUS_PENDING_PAYMENT = 'pending_payment'
    STATUS_OPEN = 'open'
    STATUS_CLOSED = 'closed'
    STATUS_CHOICES = [
        (STATUS_PENDING_PAYMENT, gettext_lazy("Чака плащане")),
        (STATUS_OPEN, gettext_lazy("Отворена")),
        (STATUS_CLOSED, gettext_lazy("Завършена")),
    ]
    PAYMENT_PENDING = 'pending'
    PAYMENT_PAID = 'paid'
    PAYMENT_COMPED = 'comped'
    PAYMENT_FAILED = 'failed'
    PAYMENT_CHOICES = [
        (PAYMENT_PENDING, gettext_lazy("Изчаква")),
        (PAYMENT_PAID, gettext_lazy("Платено")),
        (PAYMENT_COMPED, gettext_lazy("Демо такса — 0,00 USD")),
        (PAYMENT_FAILED, gettext_lazy("Неуспешно")),
    ]

    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='consultations_as_owner')
    veterinarian = models.ForeignKey(User, on_delete=models.CASCADE, related_name='consultations_as_vet')
    pet = models.ForeignKey(Pet, on_delete=models.CASCADE, related_name='consultations')
    subject = models.CharField(max_length=160, verbose_name=gettext_lazy("Тема"))
    initial_message = models.TextField(verbose_name=gettext_lazy("Опишете проблема"))
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING_PAYMENT)
    payment_status = models.CharField(max_length=12, choices=PAYMENT_CHOICES, default=PAYMENT_PENDING)
    listed_price_cents = models.PositiveIntegerField(default=1000, verbose_name=gettext_lazy("Цена на услугата (центове)"))
    stripe_session_id = models.CharField(max_length=255, blank=True, unique=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    vet_email_sent_at = models.DateTimeField(null=True, blank=True, editable=False)
    vet_push_sent_at = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta:
        ordering = ['-updated_at', '-created_at']
        indexes = [models.Index(fields=['owner', 'status'], name='consult_owner_status_idx')]

    def __str__(self):
        return f"{self.subject} — {self.pet.name}"

    @property
    def demo_price_display(self):
        return f"${self.listed_price_cents / 100:.2f}"


class ConsultationMessage(models.Model):
    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE, related_name='messages')
    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name='consultation_messages')
    body = models.TextField(max_length=5000, verbose_name=gettext_lazy("Съобщение"))
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'pk']

    def __str__(self):
        return f"{self.sender.username}: {self.body[:60]}"


class VetReview(models.Model):
    RATING_CHOICES = [(value, str(value)) for value in range(1, 6)]

    consultation = models.OneToOneField(
        Consultation, on_delete=models.CASCADE, related_name='review'
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='vet_reviews_written'
    )
    veterinarian = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='vet_reviews_received'
    )
    rating = models.PositiveSmallIntegerField(
        choices=RATING_CHOICES, verbose_name=gettext_lazy("Оценка")
    )
    comment = models.TextField(
        blank=True, max_length=2000, verbose_name=gettext_lazy("Коментар")
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = gettext_lazy("Отзив за ветеринар")
        verbose_name_plural = gettext_lazy("Отзиви за ветеринари")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(rating__gte=1) & models.Q(rating__lte=5),
                name='vet_review_rating_1_to_5',
            ),
        ]

    def __str__(self):
        return _("Отзив за %(vet)s от %(owner)s") % {
            'vet': self.veterinarian.get_full_name() or self.veterinarian.username,
            'owner': self.owner.get_full_name() or self.owner.username,
        }
