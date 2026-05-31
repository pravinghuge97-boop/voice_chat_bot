
import json
import logging
import re
import time
from typing import Optional, Dict, Any, List

from django.conf import settings
from groq import Groq

logger = logging.getLogger("apps.gemini")

PRIMARY_MODEL_NAME = "llama-3.1-8b-instant"      # Fast, handles conversation flows with low latency
SECONDARY_MODEL_NAME = "llama-3.3-70b-versatile"  # Smarter backup fallback model
TERTIARY_MODEL_NAME = "llama3-8b-8192"
FOUR_MODEL = "qwen/qwen3-32b"                           # Backup 3 - 1K RPD / 6K TPM
FIVE_MODEL = "openai/gpt-oss-120b"                      # Backup 4 - 1K RPD / 8K TPM
SIXMODEL = "openai/gpt-oss-20b"# Highly reliable third tier backup

_GROQ_CLIENT_INSTANCE: Optional[Groq] = None

def _get_groq_client() -> Groq:
    """
    Initializes and caches the Groq client instance.
    Utilizes the GROQ_API_KEY configured in your django settings.
    """
    global _GROQ_CLIENT_INSTANCE
    if _GROQ_CLIENT_INSTANCE is None:
        if not getattr(settings, "GROQ_API_KEY", None):
            logger.error("GROQ_API_KEY is not set in settings.py")
            raise ValueError("GROQ_API_KEY is not configured")
        _GROQ_CLIENT_INSTANCE = Groq(api_key=settings.GROQ_API_KEY)
    return _GROQ_CLIENT_INSTANCE


class GrokService:
    """
    Drop-in replacement for GrokService rerouting pipelines to Groq
    to ensure sub-second response latency for voice calls.
    Includes built-in loop avoidance and strict language controls.
    """
    logger = logger

    PRIMARY_MODEL = PRIMARY_MODEL_NAME
    SECONDARY_MODEL = SECONDARY_MODEL_NAME
    TERTIARY_MODEL = TERTIARY_MODEL_NAME
    FOUR_MODEL = FOUR_MODEL
    FIVE_MODEL = FIVE_MODEL
    SIX_MODEL = SIXMODEL

    @staticmethod
    def _configure_gemini():
        """Maintained strictly for backwards-compatibility checks."""
        if not getattr(settings, "GROQ_API_KEY", None):
            GrokService.logger.error("GROQ_API_KEY is not set in settings.py")
            raise ValueError("GROQ_API_KEY is not configured")

    @staticmethod
    def _clean_json_text(text: str) -> str:
        """Strips markdown block wrappers and spacing boundaries safely."""
        if not text:
            return ""
        cleaned = text.strip()
        cleaned = re.sub(r"```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned, flags=re.IGNORECASE).strip()
        return cleaned

    @staticmethod
    def _extract_json(text: str) -> Optional[Dict[str, Any]]:
        """Parses LLM output strings to guarantee structural dictionary objects."""
        if not text:
            return None

        cleaned = GrokService._clean_json_text(text)
        try:
            return json.loads(cleaned)
        except Exception:
            pass

        # Fallback searching pattern if wrapping markdown text persists
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            try:
                return json.loads(cleaned[start:end + 1])
            except Exception:
                pass

        return None

    @staticmethod
    def _build_history_text(conversation_history: List[Dict[str, str]], limit: int = 4) -> str:
        """Formats the last few turns of conversation context."""
        items = conversation_history[-limit:] if conversation_history else []
        return "\n".join([
            f"{msg.get('speaker', 'User')}: {msg.get('message', '')}"
            for msg in items
            if msg.get("message")
        ])

    @staticmethod
    def _get_context(required_documents: list, conversation_state: dict) -> Dict[str, Any]:
        """Formats active document rules and metadata."""
        docs = [str(d).strip() for d in (required_documents or []) if str(d).strip()]
        state = conversation_state or {}
        return {
            "docs_text": ", ".join(docs),
            "uploads_received": int(state.get("uploads_received", 0) or 0),
        }

    @staticmethod
    def _generate_with_retry(client: Groq, model_name: str, system_prompt: str, user_prompt: str, max_retries: int = 2):
        """
        Executes raw API generation over Groq endpoints. If a rate limit (429) is hit,
        instantly triggers a rapid backoff or bubbles up to allow fallback transitions.
        """
        for attempt in range(max_retries):
            try:
                response = client.chat.completions.create(
                    model=model_name,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ],
                    temperature=0.3,  # Lowered to prevent creative loop drift
                    max_tokens=150,
                    response_format={"type": "json_object"}  # Hardware validation for output JSON structures
                )
                return response
            except Exception as e:
                err_msg = str(e).lower()
                is_rate_limit = "429" in err_msg or "rate limit" in err_msg or "quota" in err_msg
                
                if is_rate_limit and attempt < max_retries - 1:
                    wait_time = (attempt + 1) * 1.0
                    GrokService.logger.warning(
                        f"Groq Rate Limit on {model_name}. Attempt {attempt + 1}/{max_retries}. Backoff {wait_time}s"
                    )
                    time.sleep(wait_time)
                else:
                    raise e
        raise RuntimeError("Retries exhausted on target model.")

    @staticmethod
    def _build_prompt(
        business_name: str,
        docs_text: str,
        uploads_received: int,
        history_text: str,
        user_message: str,
    ) -> str:
        """Formats the context blocks strictly into the model query."""
        return f"""
Business name: {business_name}
Required documents: {docs_text}
Uploaded documents count: {uploads_received}

Recent conversation turns:
{history_text}

User current message:
{user_message}

Return valid JSON in this exact structure:
{{
  "reply": "natural phone-call reply in matching language",
  "intent": "continue_call",
  "action": "none"
}}
"""

    @staticmethod
    def generate_conversation_reply(
        business_name: str,
        required_documents: list,
        conversation_history: list,
        user_message: str,
        conversation_state: dict = None,
        trace_id: str = ""
    ):
        """
        Handles real-time calling conversations. Prevents loops, stops Hinglish drift,
        and manages user agreements with target action states dynamically.
        """
        ctx = GrokService._get_context(required_documents, conversation_state or {})
        history_text = GrokService._build_history_text(conversation_history, limit=4)

        prompt = GrokService._build_prompt(
            business_name=business_name,
            docs_text=ctx["docs_text"],
            uploads_received=ctx["uploads_received"],
            history_text=history_text,
            user_message=user_message,
        )

        # STRICT SYSTEM INSTRUCTION GUARDRAILS TO SOLVE DRIFT AND REPETITIVE STATE TRAPS
        system_instruction = (
            "You are Pravin, a friendly human calling from OnboardIQ.\n"
            "Your call goal is to confirm if the business can upload required materials.\n\n"
            "STRICT LANGUAGE GUARDRAILS (CRITICAL):\n"
            "1. Detect the language of 'User current message' and match it with 100% accuracy.\n"
            "2. If the user replies in English (e.g., 'yes i ave', 'yes', 'hello', 'sure'), your entire response must be in English. Do NOT use Romanized Hindi (Hinglish) such as 'Aapne kya keha' or 'Aapke documents'.\n"
            "3. If the user replies in Hindi, reply ONLY in Hindi (using Devanagari script: 'हाँ', 'कृपया' etc.).\n"
            "4. If the user replies in Marathi, reply ONLY in Marathi (using Devanagari script).\n"
            "5. If the user replies in Bengali, reply ONLY in Bengali (using Bengali script).\n"
            "6. NEVER mix Hindi into English dialogues.\n\n"
            "LOOP PREVENTION & STATE CONSTRAINTS:\n"
            "- Never repeat the same question twice in a row.\n"
            "- Once the user agrees or says yes (e.g., 'yes', 'sure', 'ha', 'ha hai'), DO NOT ask if they are ready again. Immediately complete the call sequence by telling them you sent the link and setting action to 'check_sms'.\n\n"
            "CONVERSATIONAL STATE LOGIC FLOWS:\n"
            "1. IF THE USER ASKS FOR THE LINK (e.g., 'send link', 'link please', 'where to upload'):\n"
            "   - Reply: 'I have sent the link directly to your phone. You can upload them at https://onboardiq.co/upload-portal'\n"
            "   - Set 'action' to 'send_link'\n"
            "   - Set 'intent' to 'end_call'\n"
            "2. IF THE USER SAYS YES, AGREES, OR CONFIRMS THEY HAVE THE DOCUMENTS (e.g., 'yes i ave', 'yes', 'ha', 'ha hai', 'sure'):\n"
            "   - Complete the interaction. Tell them you have sent a secure upload link to their SMS and WhatsApp and ask them to check it.\n"
            "     * English response: 'Perfect! I have sent the secure upload link to your SMS and WhatsApp. Please check your phone.'\n"
            "     * Hindi response: 'बहुत बढ़िया! मैंने आपके एसएमएस और व्हाट्सएप पर सुरक्षित अपलोड लिंक भेज दिया है। कृपया अपना फोन चेक करें।'\n"
            "     * Marathi response: 'उत्कृष्ट! मी तुमच्या एसएमएस आणि व्हॉट्सॲपवर सुरक्षित अपलोड लिंक पाठवली आहे. कृपया तुमचा फोन तपासा.'\n"
            "     * Bengali response: 'চমৎকার! আমি আপনার এসএমএস এবং হোয়াটসঅ্যাপে নিরাপদ আপলোড লিঙ্কটি পাঠিয়েছি। অনুগ্রহ করে আপনার ফোনটি চেক করুন।'\n"
            "   - Set 'action' to 'check_sms'\n"
            "   - Set 'intent' to 'end_call'\n"
            "3. OTHERWISE:\n"
            "   - Be conversational, keep replies to 1-2 short sentences, and maintain the current language script format."
        )

        models_to_try = [
            GrokService.PRIMARY_MODEL,
            GrokService.SECONDARY_MODEL,
            GrokService.TERTIARY_MODEL
        ]

        client = _get_groq_client()

        for model_name in models_to_try:
            try:
                GrokService.logger.info(f"trace_id={trace_id} | Groq routing active -> model={model_name}")

                response = GrokService._generate_with_retry(
                    client=client,
                    model_name=model_name,
                    system_prompt=system_instruction,
                    user_prompt=prompt,
                    max_retries=2
                )

                text = response.choices[0].message.content.strip()
                parsed = GrokService._extract_json(text)

                if parsed and isinstance(parsed, dict) and parsed.get("reply"):
                    return {
                        "reply": str(parsed.get("reply")).strip(),
                        "intent": str(parsed.get("intent", "continue_call")),
                        "action": str(parsed.get("action", "none")),
                        "source": f"groq_{model_name}",
                        "error": ""
                    }

            except Exception as e:
                GrokService.logger.error(
                    f"trace_id={trace_id} | Groq model={model_name} failed. Moving to fallback. Error: {str(e)}"
                )
                continue

        raise RuntimeError(f"All Groq model tiers exhausted. trace_id={trace_id}")

    @staticmethod
    def generate_onboarding_message(
        business_name: str,
        required_documents: list,
        trace_id: str = ""
    ):
        """Generates the opening conversational greeting line for call routing starts."""
        docs = ", ".join([str(d).strip() for d in required_documents if str(d).strip()])

        prompt = f"""
Business name: {business_name}
Required documents: {docs}

Return valid JSON only:
{{
  "message": "your greeting here"
}}
"""

        onboarding_persona = (
            "You are Pravin from OnboardIQ.\n"
            "Write a natural opening phone greeting.\n"
            "- Sound warm and human.\n"
            "- Keep it short.\n"
            "- You can write in English, Hindi, Bengali, or Marathi depending on what feels natural."
        )

        models_to_try = [
            GrokService.PRIMARY_MODEL,
            GrokService.SECONDARY_MODEL,
            GrokService.TERTIARY_MODEL
        ]

        client = _get_groq_client()

        for model_name in models_to_try:
            try:
                response = GrokService._generate_with_retry(
                    client=client,
                    model_name=model_name,
                    system_prompt=onboarding_persona,
                    user_prompt=prompt,
                    max_retries=2
                )

                text = response.choices[0].message.content.strip()
                parsed = GrokService._extract_json(text)

                if parsed and parsed.get("message"):
                    return {
                        "text": str(parsed["message"]).strip(),
                        "source": f"groq_{model_name}",
                        "error": ""
                    }
            except Exception as e:
                GrokService.logger.error(
                    f"trace_id={trace_id} | Onboarding failed on Groq model={model_name}. Error: {str(e)}"
                )
                continue

        raise RuntimeError(f"Onboarding generation failed across all Groq options. trace_id={trace_id}")