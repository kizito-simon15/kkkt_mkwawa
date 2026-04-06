from django.db import models
from django.utils.timezone import now
from members.models import ChurchMember


class SentSMS(models.Model):
    """
    Stores details of outgoing SMS messages.
    """
    recipient = models.ForeignKey(
        ChurchMember,
        on_delete=models.CASCADE,
        related_name="sent_sms"
    )
    phone_number = models.CharField(max_length=15, help_text="Recipient's phone number.")
    message = models.TextField(help_text="Message content.")
    request_id = models.CharField(max_length=100, blank=True, default="", help_text="Provider request/message ID.")
    status = models.CharField(max_length=20, default="PENDING", help_text="SMS delivery status.")
    sent_at = models.DateTimeField(default=now, help_text="Time when the SMS was sent.")

    # tracking
    sender_user = models.ForeignKey(
        "accounts.CustomUser",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sent_sms_messages",
        help_text="User who sent this SMS."
    )
    sender_name = models.CharField(max_length=255, blank=True, default="")
    street_name = models.CharField(max_length=255, blank=True, default="")

    def __str__(self):
        return f"{self.recipient.full_name} - {self.status}"


class IncomingSMS(models.Model):
    """
    Stores SMS replies / received messages from members.
    """
    sender_phone = models.CharField(max_length=15, help_text="Phone number that sent the SMS.")
    member = models.ForeignKey(
        ChurchMember,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="incoming_sms"
    )
    message = models.TextField(help_text="Incoming SMS content.")
    provider_message_id = models.CharField(max_length=100, blank=True, default="")
    street_name = models.CharField(max_length=255, blank=True, default="")
    received_at = models.DateTimeField(default=now)
    is_read = models.BooleanField(default=False)

    def __str__(self):
        member_name = self.member.full_name if self.member else self.sender_phone
        return f"{member_name} - Incoming SMS"
