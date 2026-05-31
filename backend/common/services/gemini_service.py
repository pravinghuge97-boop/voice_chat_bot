import json
import logging
import re
import requests

from django.conf import settings

try:
    import google.generativeai as genai
except ImportError:
    genai = None


class GeminiService:

    # ---------------------------------------------------------
    # Discover Available Gemini Models
    # ---------------------------------------------------------
    @staticmethod
    def _discover_generate_model(logger, trace_id):

        preferred = []
        discovered = []

        for model in genai.list_models():

            methods = getattr(
                model,
                'supported_generation_methods',
                []
            ) or []

            if 'generateContent' in methods:

                model_name = getattr(model, 'name', '')

                clean_name = model_name.replace(
                    'models/',
                    ''
                )

                discovered.append(clean_name)

                if 'flash' in clean_name.lower():
                    preferred.append(clean_name)

        if preferred:

            logger.info(
                'trace_id=%s gemini_discovered_flash_models=%s',
                trace_id,
                ','.join(preferred)
            )

            return preferred[0], discovered

        if discovered:

            logger.info(
                'trace_id=%s gemini_discovered_models=%s',
                trace_id,
                ','.join(discovered)
            )

            return discovered[0], discovered

        return '', discovered

    # ---------------------------------------------------------
    # Generate Text From Ollama
    # ---------------------------------------------------------
    @staticmethod
    def _generate_text_ollama(prompt, trace_id=''):

        logger = logging.getLogger('apps.gemini')

        if not getattr(settings, 'OLLAMA_ENABLED', False):

            return {
                'text': '',
                'source': 'ollama',
                'error': 'Ollama disabled'
            }

        try:

            payload = {
                "model": settings.OLLAMA_MODEL,
                "prompt": prompt,
                "stream": False,
                "format": "json",
                "options": {
                    "temperature": 0.2,
                    "num_predict": getattr(settings, 'OLLAMA_MAX_TOKENS', 220),
                },
            }

            request_timeout = getattr(settings, 'OLLAMA_TIMEOUT_SECONDS', 45)
            connect_timeout = min(5, request_timeout)

            try:
                response = requests.post(
                    settings.OLLAMA_URL,
                    json=payload,
                    timeout=(connect_timeout, request_timeout),
                )
            except requests.exceptions.ReadTimeout:
                retry_timeout = max(request_timeout, getattr(settings, 'OLLAMA_RETRY_TIMEOUT_SECONDS', 90))
                response = requests.post(
                    settings.OLLAMA_URL,
                    json=payload,
                    timeout=(connect_timeout, retry_timeout),
                )

            if response.status_code != 200:

                return {
                    'text': '',
                    'source': 'ollama',
                    'error': f'Ollama HTTP {response.status_code}'
                }

            data = response.json()

            text = data.get('response', '').strip()

            if not text:

                return {
                    'text': '',
                    'source': 'ollama',
                    'error': 'Empty Ollama response'
                }

            logger.info(
                'trace_id=%s ollama_success',
                trace_id
            )

            return {
                'text': text,
                'source': f'ollama:{settings.OLLAMA_MODEL}',
                'error': ''
            }

        except requests.exceptions.ConnectionError:

            logger.warning(
                'trace_id=%s ollama_not_running',
                trace_id
            )

            return {
                'text': '',
                'source': 'ollama',
                'error': 'Ollama not running'
            }

        except Exception as e:

            logger.exception(
                'trace_id=%s ollama_error=%s',
                trace_id,
                str(e)
            )

            return {
                'text': '',
                'source': 'ollama',
                'error': str(e)
            }

    # ---------------------------------------------------------
    # Generate Text From Gemini
    # ---------------------------------------------------------
    @staticmethod
    def _generate_text(prompt, trace_id=''):

        logger = logging.getLogger('apps.gemini')

        # ---------------------------------------------------------
        # Try Ollama First
        # ---------------------------------------------------------
        ollama_result = GeminiService._generate_text_ollama(
            prompt,
            trace_id=trace_id
        )

        if ollama_result.get('text'):

            logger.info(
                'trace_id=%s using_ollama_response',
                trace_id
            )

            return ollama_result

        logger.warning(
            'trace_id=%s ollama_failed_fallback_to_gemini=%s',
            trace_id,
            ollama_result.get('error')
        )

        if getattr(settings, 'OLLAMA_ENABLED', False) and not getattr(settings, 'AI_FALLBACK_TO_GEMINI', False):
            return {
                'text': '',
                'source': 'fallback',
                'error': f"Ollama failed and Gemini fallback disabled: {ollama_result.get('error', 'unknown error')}",
            }

        # ---------------------------------------------------------
        # Gemini Fallback
        # ---------------------------------------------------------
        if not settings.GEMINI_API_KEY:

            return {
                'text': '',
                'source': 'fallback',
                'error': 'GEMINI_API_KEY is empty'
            }

        if not genai:

            return {
                'text': '',
                'source': 'fallback',
                'error': 'google.generativeai import failed'
            }

        try:

            genai.configure(
                api_key=settings.GEMINI_API_KEY
            )

            selected_model, discovered = (
                GeminiService._discover_generate_model(
                    logger,
                    trace_id
                )
            )

            candidates = [
                selected_model,
                'gemini-2.5-flash',
                'gemini-2.0-flash'
            ]

            ordered_models = []
            seen = set()

            for model in candidates:

                if model and model not in seen:

                    seen.add(model)

                    ordered_models.append(model)

            last_error = 'Unknown Error'

            for model_name in ordered_models:

                try:

                    model = genai.GenerativeModel(
                        model_name
                    )

                    response = model.generate_content(
                        prompt,
                        generation_config={
                            "temperature": 0.3,
                            "top_p": 0.8,
                            "max_output_tokens": 200,
                            "response_mime_type": "application/json",
                        }
                    )

                    if response and getattr(
                        response,
                        'text',
                        None
                    ):

                        logger.info(
                            'trace_id=%s gemini_success model=%s',
                            trace_id,
                            model_name
                        )

                        return {
                            'text': response.text.strip(),
                            'source': f'gemini:{model_name}',
                            'error': ''
                        }

                except Exception as e:

                    last_error = str(e)

                    logger.exception(
                        'trace_id=%s gemini_model_error model=%s error=%s',
                        trace_id,
                        model_name,
                        last_error
                    )

            return {
                'text': '',
                'source': 'fallback',
                'error': (
                    f'All model attempts failed: '
                    f'{last_error}. '
                    f'discovered={",".join(discovered)}'
                )
            }

        except Exception as e:

            logger.exception(
                'trace_id=%s gemini_configure_error error=%s',
                trace_id,
                str(e)
            )

            return {
                'text': '',
                'source': 'fallback',
                'error': str(e)
            }

    # ---------------------------------------------------------
    # Extract JSON Safely
    # ---------------------------------------------------------
    @staticmethod
    def _extract_json(text):

        if not text:
            return None

        try:
            return json.loads(text)
        except Exception:
            pass

        cleaned = text.strip()

        cleaned = re.sub(
            r"```json|```",
            "",
            cleaned,
            flags=re.IGNORECASE
        ).strip()

        start = cleaned.find('{')
        end = cleaned.rfind('}')

        if start == -1 or end == -1:
            return None

        candidate = cleaned[start:end + 1]

        try:
            return json.loads(candidate)
        except Exception:
            return None

    # ---------------------------------------------------------
    # Generate Initial Onboarding Message
    # ---------------------------------------------------------
    @staticmethod
    def generate_onboarding_message(
        business_name,
        required_documents,
        trace_id=''
    ):

        docs = ', '.join(required_documents)

        fallback_message = (
            f"Hello {business_name}, "
            f"we need your {docs} for onboarding verification. "
            f"The upload link has been shared on WhatsApp."
        )

        prompt = f"""
You are a professional onboarding assistant.

Generate a short and natural onboarding opening message.

Rules:
- Sound human and professional.
- Keep it under 3 lines.
- Mention WhatsApp upload link.
- Do not sound robotic.
- Do not mention AI, system, portal, backend, or automation.

Business Name:
{business_name}

Required Documents:
{docs}

IMPORTANT:
- Return valid JSON only.
- Do not add markdown.
- Do not add explanation.

Format:
{{
  "message": "your response"
}}
"""

        result = GeminiService._generate_text(
            prompt,
            trace_id=trace_id
        )

        if result['text']:

            parsed = GeminiService._extract_json(
                result['text']
            )

            if parsed and parsed.get('message'):

                return {
                    'text': parsed.get('message'),
                    'source': result['source'],
                    'error': ''
                }

        return {
            'text': fallback_message,
            'source': 'fallback',
            'error': ''
        }

    # ---------------------------------------------------------
    # Generate AI Conversation Reply
    # ---------------------------------------------------------
    @staticmethod
    def generate_conversation_reply(
        business_name,
        required_documents,
        conversation_history,
        user_message,
        conversation_state=None,
        trace_id=''
    ):

        docs = ', '.join(required_documents)

        fallback_reply = (
            f"Thank you. Please upload your {docs}. "
            f"The WhatsApp upload link has already been shared."
        )

        history_text = '\n'.join([
            f"{msg['speaker']}: {msg['message']}"
            for msg in conversation_history[-10:]
        ])

        state = conversation_state or {}

        state_text = f"""
Link Shared: {"Yes" if state.get("link_shared") else "No"}
Upload Pending: {"Yes" if state.get("upload_pending") else "No"}
Documents Confirmed: {"Yes" if state.get("documents_confirmed") else "No"}
Follow Up Requested: {"Yes" if state.get("followup_requested") else "No"}
"""

        prompt = f"""
You are a professional onboarding AI assistant.

Your job is to help businesses complete onboarding document collection naturally.

STRICT RULES:
- Reply naturally and conversationally.
- Keep replies short.
- Do NOT sound robotic.
- Understand the user's latest message carefully.
- Mention WhatsApp only for link sharing.
- Never mention AI or automation.
- Return JSON only.

Business Name:
{business_name}

Required Documents:
{docs}

Conversation State:
{state_text}

Conversation History:
{history_text}

Latest User Message:
{user_message}

Allowed intents:
- continue_call
- ready_for_upload
- follow_up_required
- already_uploaded
- user_confused
- user_busy

Allowed actions:
- none
- send_whatsapp_link
- send_email_link
- schedule_followup

IMPORTANT:
- Return valid JSON only.
- Do not add markdown.
- Do not add explanations.
- Ensure reply field always contains text.

Format:
{{
  "reply": "your reply",
  "intent": "continue_call",
  "action": "none"
}}
"""

        result = GeminiService._generate_text(
            prompt,
            trace_id=trace_id
        )

        if not result['text']:

            return {
                'reply': fallback_reply,
                'intent': 'continue_call',
                'action': 'none',
                'source': 'fallback',
                'error': ''
            }

        parsed = GeminiService._extract_json(
            result['text']
        )

        if not parsed:

            return {
                'reply': fallback_reply,
                'intent': 'continue_call',
                'action': 'none',
                'source': result['source'],
                'error': 'Invalid JSON response'
            }

        reply = str(
            parsed.get('reply', '')
        ).strip()

        if not reply:
            reply = fallback_reply

        intent = str(
            parsed.get('intent', 'continue_call')
        ).strip()

        action = str(
            parsed.get('action', 'none')
        ).strip()

        allowed_intents = [
            'continue_call',
            'ready_for_upload',
            'follow_up_required',
            'already_uploaded',
            'user_confused',
            'user_busy'
        ]

        allowed_actions = [
            'none',
            'send_whatsapp_link',
            'send_email_link',
            'schedule_followup'
        ]

        if intent not in allowed_intents:
            intent = 'continue_call'

        if action not in allowed_actions:
            action = 'none'

        return {
            'reply': reply,
            'intent': intent,
            'action': action,
            'source': result['source'],
            'error': ''
        }
