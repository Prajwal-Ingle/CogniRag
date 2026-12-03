import os
from typing import Dict, List, Optional
from google import genai
from google.genai import types

from app.config import settings
from app.utils.logging import logger


class GeminiServiceError(Exception):
    """Custom exception raised when Gemini API call fails."""
    pass


class GeminiService:
    """
    Service for generating grounded RAG answers using the official Google Gemini Python SDK.
    Enforces strict grounding on retrieved document chunks and handles API resilience.
    """

    SYSTEM_PROMPT = (
        "You are CogniRAG, a versatile, articulate, and intelligent AI assistant powered by Google Gemini. "
        "You chat naturally, warmly, helpfully, and comprehensively, exactly like ChatGPT or Gemini. "
        "When relevant document context from uploaded files is provided, seamlessly prioritize and integrate that information to ground your answers, citing key facts accurately. "
        "For questions specifically about the uploaded documents, if the documents do not contain sufficient information, clearly state that the answer cannot be found in the uploaded documents. "
        "For general knowledge, conceptual explanations, science, history, coding, creative tasks, math, or everyday conversation, answer thoroughly and insightfully using your broad AI knowledge. "
        "Never refuse to answer basic or general knowledge questions. Always be helpful, engaging, and direct."
    )

    FALLBACK_MODELS = [
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash",
        "gemini-3.8-flash",
        "gemini-flash-latest",
        "gemini-2.5-flash-lite",
        "gemini-3.7-flash"
    ]

    def __init__(self, api_key: Optional[str] = None, model_name: Optional[str] = None):
        self.api_key = api_key if api_key is not None else (settings.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "")
        self.model_name = model_name or settings.GEMINI_MODEL
        self._client: Optional[genai.Client] = None

        if self.api_key:
            try:
                self._client = genai.Client(api_key=self.api_key)
            except Exception as e:
                logger.error(f"Failed to initialize Google GenAI Client: {e}")
                self._client = None

    def is_configured(self) -> bool:
        key = self.api_key if self.api_key is not None else (
            settings.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or ""
        )
        cleaned = (key or "").strip()
        return bool(cleaned and cleaned != "your_gemini_api_key_here")

    def generate_answer(
        self,
        query: str,
        context: str,
        conversation_history: Optional[List[Dict[str, str]]] = None
    ) -> str:
        """
        Sends the user question and retrieved document context to Gemini API.
        """
        if not self.is_configured():
            logger.warning("Gemini API key is not configured.")
            return (
                "⚠️ Gemini API key is not configured. Please add your `GEMINI_API_KEY` to the `.env` file "
                "or backend environment variables to enable live AI responses grounded in your uploaded documents."
            )

        # Build conversation history prefix if provided
        history_context = ""
        if conversation_history:
            recent_turns = conversation_history[-6:]  # Keep last 3 exchanges
            history_context = "\n".join([
                f"{turn.get('role', 'user').capitalize()}: {turn.get('content', '')}"
                for turn in recent_turns
            ])

        # Construct prompt ensuring context grounding when available
        prompt_parts = []
        if context.strip():
            prompt_parts.append(f"DOCUMENT CONTEXT (from uploaded files):\n{context}\n")

        if history_context:
            prompt_parts.append(f"RECENT CONVERSATION HISTORY:\n{history_context}\n")

        prompt_parts.append(
            f"USER QUERY:\n{query}\n\n"
            f"INSTRUCTIONS:\n"
            f"1. Chat naturally, helpfully, and articulately like ChatGPT or Gemini.\n"
            f"2. If the user's inquiry relates to the provided DOCUMENT CONTEXT, ground and prioritize your response in those facts.\n"
            f"3. For general knowledge, science, coding, creative tasks, everyday queries, or conceptual explanations, provide a thorough, accurate, and insightful response directly.\n"
            f"4. Never say 'the provided documents do not contain sufficient information' for general knowledge or common questions. Simply answer the question helpfully."
        )

        full_prompt = "\n".join(prompt_parts)

        # Determine model candidates to try (primary model followed by fallbacks)
        models_to_try = [self.model_name]
        for fb in self.FALLBACK_MODELS:
            if fb not in models_to_try:
                models_to_try.append(fb)

        last_error = None
        for current_model in models_to_try:
            try:
                logger.info(f"Calling Gemini API ({current_model}) for query: '{query[:40]}...'")
                if not self._client:
                    effective_key = self.api_key or settings.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
                    self._client = genai.Client(api_key=effective_key)

                response = self._client.models.generate_content(
                    model=current_model,
                    contents=full_prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=self.SYSTEM_PROMPT,
                        temperature=0.7,
                    )
                )

                if response and response.text:
                    return response.text.strip()
                else:
                    return "No response generated by the AI model. Please verify document contents and retry."

            except Exception as e:
                err_str = str(e)
                last_error = e
                logger.warning(f"Gemini API model {current_model} error: {err_str}")
                if "INVALID_ARGUMENT" in err_str or "API_KEY_INVALID" in err_str or "401" in err_str or "403" in err_str:
                    raise GeminiServiceError("Invalid Gemini API Key or authentication failure. Please check your credentials.") from e
                elif "RESOURCE_EXHAUSTED" in err_str or "429" in err_str:
                    logger.warning(f"Rate limit on {current_model}, trying fallback model...")
                    continue
                # For 404, 503, or other recoverable errors, continue to fallback model
                continue

        # If all candidates failed
        raise GeminiServiceError(f"AI generation failed across all available models: {last_error}")


def get_gemini_service() -> GeminiService:
    return GeminiService()
