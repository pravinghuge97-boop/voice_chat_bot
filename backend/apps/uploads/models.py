from pathlib import Path
from uuid import uuid4

from django.db import models

from apps.leads.models import Lead


def upload_path(instance, filename):
    ext = Path(filename).suffix.lower()
    return f'doc_{instance.session.lead_id}_{uuid4().hex}{ext}'


class UploadSession(models.Model):
    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name='upload_sessions')
    token = models.CharField(max_length=128, unique=True)
    required_documents = models.JSONField(default=list)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)


class UploadedDocument(models.Model):
    session = models.ForeignKey(UploadSession, on_delete=models.CASCADE, related_name='documents')
    file = models.FileField(upload_to=upload_path)
    uploaded_by_name = models.CharField(max_length=255, blank=True)
    document_type = models.CharField(max_length=100, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)
