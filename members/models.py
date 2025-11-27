import random
import string
from datetime import date

from django.db import models
from django.core.validators import RegexValidator
from django.utils.timezone import now
from django.core.exceptions import ValidationError
from settings.models import Cell


class ChurchMember(models.Model):
    """
    Model to represent a church member.
    Inalingana na UI mpya:
    - DOB si lazima (UI inakusanya umri tu, wa hiari).
    - address = Mtaa (uchaguzi kupitia modal).
    - Maswali ya ndiyo/hapana kwa ubatizo/kipaimara.
    - Swali jipya: receives_holy_communion (Ndiyo/Hapana, hiari).
    """

    # Validators
    phone_validator = RegexValidator(
        regex=r'^255\d{9}$',
        message="Phone number must be in the format: 255XXXXXXXXX (9 digits after 255)."
    )
    email_validator = RegexValidator(
        regex=r'^[a-zA-Z0-9._%+-]+@gmail\.com$',
        message="Email must be a valid Gmail address and end with '@gmail.com'."
    )
    # Ruhusu tupu AU 255XXXXXXXXX kwa simu ya dharura
    emergency_phone_validator = RegexValidator(
        regex=r'^(?:255\d{9})?$',
        message="Emergency phone must be empty or in the format 255XXXXXXXXX."
    )

    # Unique Member ID
    member_id = models.CharField(
        max_length=20,
        unique=True,
        blank=True,
        null=True,
        help_text="Unique ID consisting of a highly randomized mix of 10 letters and 10 numbers."
    )

    # Status Field
    STATUS_CHOICES = [
        ('Active', 'Active'),
        ('Inactive', 'Inactive'),
        ('Pending', 'Pending'),
    ]
    status = models.CharField(
        max_length=10,
        choices=STATUS_CHOICES,
        default='Pending',
        help_text="Indicates whether the church member is active, inactive, or pending."
    )

    # Date Created
    date_created = models.DateTimeField(
        default=now,
        editable=False,
        help_text="Date and time when the member was created."
    )

    # Basic Information
    full_name = models.CharField(max_length=255, help_text="Full name of the church member.")

    # DOB sasa hiari (UI inatumia 'Umri' tu; hatuhifadhi umri, ila unaweza kuutokea kupitia property)
    date_of_birth = models.DateField(
        blank=True,
        null=True,
        help_text="Date of birth (optional)."
    )

    gender = models.CharField(
        max_length=10,
        choices=[('Male', 'Male'), ('Female', 'Female')],
        help_text="Gender of the church member."
    )
    phone_number = models.CharField(
        max_length=12,
        unique=True,
        validators=[phone_validator],
        help_text="Phone number in the format: 255XXXXXXXXX."
    )
    email = models.EmailField(
        blank=True,
        null=True,
        validators=[email_validator],
        help_text="Email address (must end with '@gmail.com')."
    )

    # 'address' tunaitumia kama MTAA (kutoka kwenye modal ya UI)
    address = models.TextField(help_text="Mtaa wa msharika (mf. MKWAWA/IKONONGO/FRELIMO/ITAMBA).")

    # Cell
    cell = models.ForeignKey(
        Cell,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="members",
        help_text="The cell this church member belongs to."
    )

    # Baptism Fields
    is_baptised = models.BooleanField(default=False, help_text="Has the member been baptized?")
    date_of_baptism = models.DateField(blank=True, null=True, help_text="Date of baptism (if baptized).")
    baptism_certificate = models.FileField(
        upload_to='baptism_certificates/',
        blank=True,
        null=True,
        help_text="Upload baptism certificate or document."
    )

    # Holy Communion (swali jipya kwenye UI)
    receives_holy_communion = models.BooleanField(
        blank=True,
        null=True,
        help_text="Does the member receive Holy Communion? (Yes/No, optional)."
    )

    # Confirmation Fields
    date_confirmed = models.DateField(blank=True, null=True, help_text="Date of confirmation (if confirmed).")
    confirmation_certificate = models.FileField(
        upload_to='confirmation_certificates/',
        blank=True,
        null=True,
        help_text="Upload Confirmation certificate or document."
    )
    is_confirmed = models.BooleanField(default=False, help_text="Has the member been confirmed?")

    # Leadership Status
    is_this_church_member_a_leader = models.BooleanField(
        default=False,
        help_text="Indicates whether this church member is a leader."
    )

    # Marital Status
    marital_status = models.CharField(
        max_length=20,
        choices=[
            ('Single', 'Single'),
            ('Married', 'Married'),
            ('Divorced', 'Divorced'),
            ('Widowed', 'Widowed'),
        ],
        help_text="Marital status of the church member."
    )
    date_of_marriage = models.DateField(blank=True, null=True, help_text="Date of marriage (if married).")

    # Emergency Contact (optional, tumeiweka NDANI ya darasa sahihi)
    emergency_contact_name = models.CharField(
        max_length=255,
        blank=True,
        help_text="Name of the person to contact during an emergency."
    )
    emergency_contact_phone = models.CharField(
        max_length=12,
        blank=True,
        validators=[emergency_phone_validator],
        help_text="Phone number of the emergency contact (255XXXXXXXXX) au acha tupu."
    )

    # Other Details
    passport = models.ImageField(
        upload_to='church_member_passports/',
        blank=True,
        null=True,
        help_text="Upload the passport photo of the member."
    )

    class Meta:
        ordering = ['-date_created']
        verbose_name = "Church Member"
        verbose_name_plural = "Church Members"

    def __str__(self):
        return f"{self.full_name} ({self.phone_number}) - {self.status} - Confirmed: {self.is_confirmed} - Leader: {self.is_this_church_member_a_leader}"

    @property
    def age(self):
        """
        Umri unaokadiriwa ukitokana na DOB (kama ipo).
        UI yako inaingiza 'Umri' tu; hatuhifadhi 'age' moja kwa moja.
        """
        if not self.date_of_birth:
            return None
        today = date.today()
        return (
            today.year - self.date_of_birth.year
            - ((today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day))
        )

    def generate_unique_member_id(self):
        """
        Generates a highly randomized unique 20-character member ID.
        """
        while True:
            characters = list(
                ''.join(random.choices(string.ascii_uppercase, k=10)) +
                ''.join(random.choices(string.digits, k=10))
            )
            random.shuffle(characters)
            member_id = ''.join(characters)
            if not ChurchMember.objects.filter(member_id=member_id).exists():
                return member_id

    def clean(self):
        """
        Uthibitisho mdogo kulingana na majibu ya ndiyo/hapana.
        """
        super().clean()
        if not self.is_baptised and self.date_of_baptism:
            raise ValidationError({'date_of_baptism': "Weka tarehe ya ubatizo endapo umebatizwa (Ndiyo)."})
        if not self.is_confirmed and self.date_confirmed:
            raise ValidationError({'date_confirmed': "Weka tarehe ya kipaimara endapo umepata kipaimara (Ndiyo)."})

    def save(self, *args, **kwargs):
        """
        Overrides save to:
        - Generate member_id if not set.
        - (Hiari) Tuma SMS ukibadilishwa kuwa Active — tazama views.py pia.
        """
        original_status = None
        if self.pk:
            try:
                original_status = ChurchMember.objects.only('status').get(pk=self.pk).status
            except ChurchMember.DoesNotExist:
                original_status = None

        if not self.member_id:
            self.member_id = self.generate_unique_member_id()

        self.full_clean()
        super().save(*args, **kwargs)

        # Ukiamua kuacha notification ya SMS ndani ya model:
        if original_status != 'Active' and self.status == 'Active':
            try:
                from sms.utils import send_sms
                approval_message = (
                    f"Hongera {self.full_name}! "
                    f"Umeidhinishwa kuwa mshirika hai wa KKKT Mkwawa. "
                    f"Kitambulisho chako cha uanachama ni {self.member_id}. "
                    f"Tumia ID hii kuomba akaunti au kubadilisha nenosiri kupitia "
                    f"https://www.kkktmkwawa.com/accounts/request-account/. "
                    f"Karibu sana katika jumuiya yetu!"
                )
                send_sms(to=self.phone_number, message=approval_message, member=self)
            except Exception:
                # Usizuie save kwa kosa la SMS
                pass
