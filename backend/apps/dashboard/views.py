import logging
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.leads.models import Lead, LeadStatus
from apps.ai_calling.models import CallLog
from apps.uploads.models import UploadedDocument

logger = logging.getLogger(__name__)


class DashboardSummaryView(APIView):
    def get(self, request):
        try:
            summary = {
                'total_leads': Lead.objects.count(),
                'pending_uploads': Lead.objects.filter(status=LeadStatus.PENDING).count(),
                'completed_uploads': Lead.objects.filter(status=LeadStatus.UPLOADED).count(),
                'follow_up_required': Lead.objects.filter(status=LeadStatus.FOLLOW_UP).count(),
            }
            recent_activity = list(
                CallLog.objects.select_related('lead').order_by('-created_at')[:10].values(
                    'id', 'status', 'created_at', 'lead__business_name', 'whatsapp_link_sent'
                )
            )
            recent_uploads = list(
                UploadedDocument.objects.select_related('session__lead').order_by('-uploaded_at')[:10].values(
                    'id',
                    'uploaded_by_name',
                    'uploaded_at',
                    'file',
                    'session__lead__business_name',
                )
            )
            return Response({
                'summary': summary,
                'recent_activity': recent_activity,
                'recent_uploads': recent_uploads,
            })
        except Exception:
            logger.exception('Unexpected error in DashboardSummaryView.get')
            return Response({'detail': 'Internal server error'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
