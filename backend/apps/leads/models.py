from django.db import models


class LeadStatus(models.TextChoices):
    PENDING = 'pending', 'Pending'
    UPLOADED = 'uploaded', 'Uploaded'
    FOLLOW_UP = 'follow_up', 'Follow-up Required'


class Lead(models.Model):
    business_name = models.CharField(max_length=255)
    phone_number = models.CharField(max_length=20)
    required_documents = models.JSONField(default=list)
    status = models.CharField(max_length=20, choices=LeadStatus.choices, default=LeadStatus.PENDING)
    last_call_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.business_name
