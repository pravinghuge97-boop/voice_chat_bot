import logging
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.generics import ListAPIView
from apps.leads.models import Lead
from .models import CallLog, ConversationSession
from .serializers import CallLogSerializer
from .services import CallWorkflowService

logger = logging.getLogger(__name__)


class StartCallView(APIView):
    def post(self, request):
        try:
            lead_id = request.data.get('lead_id')
            # ai_provider = request.data.get('ai_provider', 'gemini')
            lead = Lead.objects.filter(id=lead_id).first()
            if not lead:
                return Response({'detail': 'Lead not found'}, status=status.HTTP_404_NOT_FOUND)
            data = CallWorkflowService.start_call(
                lead,
                frontend_base_url=request.headers.get('Origin', ''),
                # ai_provider=ai_provider,
            )
            return Response(data, status=status.HTTP_200_OK)
        except Exception:
            logger.exception('Unexpected error in StartCallView.post')
            return Response({'detail': 'Internal server error'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class CallLogsView(ListAPIView):
    queryset = CallLog.objects.select_related('lead').all().order_by('-created_at')
    serializer_class = CallLogSerializer


class AIChatView(APIView):
    def post(self, request):
        try:
            lead_id = request.data.get('lead_id')
            lead = Lead.objects.filter(id=lead_id).first()
            if not lead:
                return Response({'detail': 'Lead not found'}, status=status.HTTP_404_NOT_FOUND)
            msg = CallWorkflowService.start_call(lead, frontend_base_url=request.headers.get('Origin', ''))
            return Response({'ai_response': msg['transcript'], 'upload_url': msg['upload_url']})
        except Exception:
            logger.exception('Unexpected error in AIChatView.post')
            return Response({'detail': 'Internal server error'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class StartLiveConversationView(APIView):
    def post(self, request):
        try:
            lead_id = request.data.get('lead_id')
            lead = Lead.objects.filter(id=lead_id).first()
            if not lead:
                return Response({'detail': 'Lead not found'}, status=status.HTTP_404_NOT_FOUND)
            return Response(CallWorkflowService.start_live_conversation(lead))
        except Exception:
            logger.exception('Unexpected error in StartLiveConversationView.post')
            return Response({'detail': 'Internal server error'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class LiveConversationMessageView(APIView):
    def post(self, request):
        try:
            session_id = request.data.get('session_id')
            user_message = request.data.get('user_message', '').strip()
            session = ConversationSession.objects.filter(id=session_id).first()
            if not session:
                return Response({'detail': 'Session not found'}, status=status.HTTP_404_NOT_FOUND)
            if not user_message:
                return Response({'detail': 'user_message is required'}, status=status.HTTP_400_BAD_REQUEST)
            return Response(CallWorkflowService.handle_live_message(session, user_message, frontend_base_url=request.headers.get('Origin', '')))
        except Exception:
            logger.exception('Unexpected error in LiveConversationMessageView.post')
            return Response({'detail': 'Internal server error'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
