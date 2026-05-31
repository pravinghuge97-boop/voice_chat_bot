import logging
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.leads.models import LeadStatus
from .models import UploadSession, UploadedDocument
from .serializers import UploadSessionSerializer

ALLOWED_EXTENSIONS = {'.pdf', '.jpg', '.jpeg', '.png'}

logger = logging.getLogger(__name__)


class UploadSessionDetailsView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, token):
        try:
            session = UploadSession.objects.select_related('lead').filter(token=token, is_active=True).first()
            if not session:
                return Response({'detail': 'Invalid or expired token'}, status=status.HTTP_404_NOT_FOUND)
            return Response(UploadSessionSerializer(session, context={'request': request}).data)
        except Exception:
            logger.exception('Unexpected error in UploadSessionDetailsView.get')
            return Response({'detail': 'Internal server error'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class PublicUploadView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        try:
            token = request.data.get('token')
            uploaded_by_name = request.data.get('uploaded_by_name', '').strip()
            session = UploadSession.objects.select_related('lead').filter(token=token, is_active=True).first()
            if not session:
                return Response({'detail': 'Invalid token'}, status=status.HTTP_400_BAD_REQUEST)

            files = request.FILES.getlist('files')
            if not files:
                return Response({'detail': 'No files provided'}, status=status.HTTP_400_BAD_REQUEST)
            if not uploaded_by_name:
                return Response({'detail': 'Uploader name is required'}, status=status.HTTP_400_BAD_REQUEST)

            created_docs = []
            for f in files:
                ext = f'.{f.name.rsplit(".", 1)[-1].lower()}' if '.' in f.name else ''
                if ext not in ALLOWED_EXTENSIONS:
                    return Response(
                        {'detail': f'Unsupported file type for {f.name}. Allowed: PDF, JPG, JPEG, PNG'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                created_docs.append(UploadedDocument.objects.create(
                    session=session,
                    file=f,
                    uploaded_by_name=uploaded_by_name,
                    document_type=request.data.get('document_type', 'general'),
                ))

            session.lead.status = LeadStatus.UPLOADED
            session.lead.save(update_fields=['status', 'updated_at'])
            serialized = UploadSessionSerializer(session, context={'request': request}).data
            return Response({
                'detail': 'Upload successful',
                'uploaded_count': len(created_docs),
                'documents': serialized['documents'],
            })
        except Exception:
            logger.exception('Unexpected error in PublicUploadView.post')
            return Response({'detail': 'Internal server error'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
