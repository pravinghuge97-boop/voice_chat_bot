from django.db import models
from apps.leads.models import Lead


class CallStatus(models.TextChoices):
    RINGING = 'ringing', 'Ringing'
    CONNECTING = 'connecting', 'Connecting'
    AI_SPEAKING = 'ai_speaking', 'AI Speaking'
    COMPLETED = 'completed', 'Completed'


class CallLog(models.Model):
    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name='call_logs')
    status = models.CharField(max_length=20, choices=CallStatus.choices)
    transcript = models.TextField(blank=True)
    whatsapp_link_sent = models.BooleanField(default=False)
    whatsapp_failure_reason = models.CharField(max_length=255, blank=True)
    follow_up_status = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.lead.business_name} - {self.status}'


class ConversationSession(models.Model):
    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name='conversation_sessions')
    upload_token = models.CharField(max_length=128, blank=True)
    is_completed = models.BooleanField(default=False)
    completion_reason = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class ConversationTurn(models.Model):
    SPEAKER_CHOICES = (
        ('ai', 'AI'),
        ('user', 'User'),
    )
    session = models.ForeignKey(ConversationSession, on_delete=models.CASCADE, related_name='turns')
    speaker = models.CharField(max_length=10, choices=SPEAKER_CHOICES)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
