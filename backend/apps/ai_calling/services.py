import logging
import secrets
import uuid
from pathlib import Path
import sys
from django.conf import settings
from django.utils import timezone
from apps.ai_calling.models import CallLog, CallStatus, ConversationSession, ConversationTurn
from apps.leads.models import LeadStatus
from apps.uploads.models import UploadSession
try:
    from common.services.gemini_service import GeminiService
    from common.services.groq_service import GrokService
except ModuleNotFoundError:
    # Fallback for runtimes launched from repository root where `backend` is not on sys.path.
    backend_dir = Path(__file__).resolve().parents[2]
    if str(backend_dir) not in sys.path:
        sys.path.insert(0, str(backend_dir))
    from common.services.gemini_service import GeminiService
    from common.services.groq_service import GrokService


class CallWorkflowService:
    @staticmethod
    def _resolve_frontend_base(frontend_base_url=''):
        candidate = (frontend_base_url or '').strip().rstrip('/')
        if candidate.startswith('http://') or candidate.startswith('https://'):
            return candidate
        return settings.FRONTEND_BASE_URL.rstrip('/')

    @staticmethod
    def start_call(lead, frontend_base_url=''):
        logger = logging.getLogger('apps.calling')
        trace_id = str(uuid.uuid4())
        base_url = CallWorkflowService._resolve_frontend_base(frontend_base_url)

        UploadSession.objects.filter(lead=lead, is_active=True).update(is_active=False)
        token = secrets.token_urlsafe(16)
        UploadSession.objects.create(
            lead=lead,
            token=token,
            required_documents=lead.required_documents,
            is_active=True,
        )

        ai_result = GrokService.generate_onboarding_message(lead.business_name, lead.required_documents, trace_id=trace_id)
        logger.info('trace_id=%s lead_id=%s ai_source=%s ai_error=%s', trace_id, lead.id, ai_result['source'], ai_result['error'])

        transcript = ai_result['text']
        final_log = None
        for status in [CallStatus.RINGING, CallStatus.CONNECTING, CallStatus.AI_SPEAKING, CallStatus.COMPLETED]:
            final_log = CallLog.objects.create(
                lead=lead,
                status=status,
                transcript=transcript if status == CallStatus.AI_SPEAKING else '',
                whatsapp_link_sent=(status == CallStatus.COMPLETED),
                whatsapp_failure_reason='',
                follow_up_status='none',
            )

        lead.last_call_at = timezone.now()
        lead.save(update_fields=['last_call_at', 'updated_at'])

        return {
            'call_log_id': final_log.id if final_log else None,
            'status': CallStatus.COMPLETED,
            'transcript': transcript,
            'ai_source': ai_result['source'],
            'ai_error': ai_result['error'],
            'trace_id': trace_id,
            'upload_url': f"{base_url}/upload/{token}",
            'message': 'WhatsApp upload link sent successfully',
        }

    @staticmethod
    def start_live_conversation(lead):
        session = ConversationSession.objects.create(lead=lead)
        ai_opening = (
            f'Hello {lead.business_name}, I am Pravin from OnboardIQ. '
            f'Please confirm in English if you can share: {", ".join(lead.required_documents)}.'
        )
        ConversationTurn.objects.create(session=session, speaker='ai', message=ai_opening)
        return {
            'session_id': session.id,
            'lead_id': lead.id,
            'lead_name': lead.business_name,
            'ai_message': ai_opening,
            'is_completed': session.is_completed,
        }

    @staticmethod
    def handle_live_message(session, user_message, frontend_base_url=''):
        trace_id = str(uuid.uuid4())
        base_url = CallWorkflowService._resolve_frontend_base(frontend_base_url)
        ConversationTurn.objects.create(session=session, speaker='user', message=user_message)

        history = list(session.turns.order_by('created_at').values('speaker', 'message'))
        ai = GrokService.generate_conversation_reply(
            session.lead.business_name,
            session.lead.required_documents,
            history,
            user_message,
            trace_id=trace_id,
        )

        ai_message = ai['reply']
        upload_url = ''

        normalized_user_message = (user_message or '').lower()
        user_seems_ready = any(
            phrase in normalized_user_message
            for phrase in ['ready', 'upload now', 'can upload', 'send link', 'share link', 'yes i can', 'give me link', 'where is link', 'link']
        )
        normalized_ai_message = (ai_message or '').lower()
        ai_promises_link = any(
            phrase in normalized_ai_message
            for phrase in ['send you a whatsapp link', 'share the documents now', 'upload link', 'whatsapp link']
        )
        should_share_link = (
            ai.get('intent') == 'ready_for_upload'
            or ai.get('action') == 'send_whatsapp_link'
            or user_seems_ready
            or ai_promises_link
        )

        if should_share_link:
            UploadSession.objects.filter(lead=session.lead, is_active=True).update(is_active=False)
            token = secrets.token_urlsafe(16)
            UploadSession.objects.create(
                lead=session.lead,
                token=token,
                required_documents=session.lead.required_documents,
                is_active=True,
            )
            session.upload_token = token
            session.is_completed = True
            session.completion_reason = 'upload_link_shared'
            session.save(update_fields=['upload_token', 'is_completed', 'completion_reason', 'updated_at'])

            session.lead.status = LeadStatus.PENDING
            session.lead.last_call_at = timezone.now()
            session.lead.save(update_fields=['status', 'last_call_at', 'updated_at'])

            upload_url = f"{base_url}/upload/{token}"
            if ai.get('intent') != 'ready_for_upload':
                ai['intent'] = 'ready_for_upload'
            ai_message = f"{ai_message}\nUpload link shared: {upload_url}"
            CallLog.objects.create(
                lead=session.lead,
                status=CallStatus.COMPLETED,
                transcript=ai_message,
                whatsapp_link_sent=True,
                whatsapp_failure_reason='',
                follow_up_status='completed',
            )

        elif ai['intent'] == 'follow_up_required':
            session.lead.status = LeadStatus.FOLLOW_UP
            session.lead.last_call_at = timezone.now()
            session.lead.save(update_fields=['status', 'last_call_at', 'updated_at'])
            CallLog.objects.create(
                lead=session.lead,
                status=CallStatus.COMPLETED,
                transcript=ai_message,
                whatsapp_link_sent=False,
                whatsapp_failure_reason='Lead requested follow-up before sharing documents',
                follow_up_status='required',
            )

        ConversationTurn.objects.create(session=session, speaker='ai', message=ai_message)

        return {
            'session_id': session.id,
            'ai_message': ai_message,
            'ai_source': ai['source'],
            'ai_error': ai['error'],
            'intent': ai['intent'],
            'is_completed': session.is_completed,
            'upload_url': upload_url,
            'trace_id': trace_id,
            'turns': list(session.turns.order_by('created_at').values('speaker', 'message', 'created_at')),
        }
