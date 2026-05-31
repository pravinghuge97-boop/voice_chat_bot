from rest_framework import serializers
from .models import UploadSession, UploadedDocument


class UploadSessionSerializer(serializers.ModelSerializer):
    business_name = serializers.CharField(source='lead.business_name', read_only=True)
    documents = serializers.SerializerMethodField()

    def get_documents(self, obj):
        items = []
        for document in obj.documents.all().order_by('-uploaded_at'):
            file_url = document.file.url if document.file else ''
            items.append({
                'id': document.id,
                'uploaded_by_name': document.uploaded_by_name,
                'document_type': document.document_type,
                'uploaded_at': document.uploaded_at,
                'file': file_url,
                'file_url': file_url,
                'name': document.file.name.split('/')[-1] if document.file else '',
            })
        return items

    class Meta:
        model = UploadSession
        fields = ['id', 'token', 'business_name', 'required_documents', 'is_active', 'created_at', 'documents']


class UploadedDocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = UploadedDocument
        fields = '__all__'
