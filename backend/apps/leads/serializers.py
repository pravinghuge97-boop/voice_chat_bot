from rest_framework import serializers
from .models import Lead


class LeadSerializer(serializers.ModelSerializer):
    uploaded_documents = serializers.SerializerMethodField()

    def get_uploaded_documents(self, obj):
        documents = []
        sessions = obj.upload_sessions.prefetch_related('documents').all()
        for session in sessions:
            for document in session.documents.all():
                file_url = document.file.url if document.file else ''
                documents.append({
                    'id': document.id,
                    'name': document.file.name.split('/')[-1] if document.file else '',
                    'document_type': document.document_type,
                    'uploaded_by_name': document.uploaded_by_name,
                    'uploaded_at': document.uploaded_at,
                    'file_url': file_url,
                    'file': file_url,
                })
        return sorted(documents, key=lambda item: item['uploaded_at'], reverse=True)

    class Meta:
        model = Lead
        fields = '__all__'
