import time
from typing import Any
from google import genai
from google.genai import types
from config import get_api_keys, get_model_chain


class GeminiRouterClient:
    """Calls Gemini with dual API key rotation and multi-model fallback."""

    def __init__(self) -> None:
        self.api_keys = get_api_keys()
        self.model_chain = get_model_chain()

    def _mask_key_label(self, idx: int) -> str:
        return f"KEY_{idx + 1}"

    def generate(
        self,
        prompt: str,
        system_instruction: str = "",
        temperature: float = 0.2,
    ) -> dict[str, Any]:
        """
        Try (model x api_key) combinations until one succeeds.
        Returns dict with: text, model_used, key_label, latency_ms, attempts, error.
        """
        start_time = time.perf_counter()
        attempts: list[dict[str, Any]] = []

        if not self.api_keys:
            return {
                "text": "",
                "model_used": None,
                "key_label": None,
                "latency_ms": round((time.perf_counter() - start_time) * 1000, 1),
                "attempts": [{"status": "error", "reason": "No Gemini API keys configured"}],
                "error": "No Gemini API keys found. Set GOOGLE_API_KEY_1 and GOOGLE_API_KEY_2 in .env or Streamlit Secrets.",
            }

        config = types.GenerateContentConfig(
            system_instruction=system_instruction if system_instruction else None,
            temperature=temperature,
        )

        for model_name in self.model_chain:
            for key_idx, api_key in enumerate(self.api_keys):
                key_label = self._mask_key_label(key_idx)
                attempt_start = time.perf_counter()
                try:
                    client = genai.Client(api_key=api_key)
                    response = client.models.generate_content(
                        model=model_name,
                        contents=prompt,
                        config=config,
                    )
                    output_text = (response.text or "").strip()
                    if not output_text:
                        raise ValueError("Empty response returned by model")

                    attempt_ms = round((time.perf_counter() - attempt_start) * 1000, 1)
                    attempts.append({
                        "model": model_name,
                        "key": key_label,
                        "status": "success",
                        "latency_ms": attempt_ms,
                    })
                    total_ms = round((time.perf_counter() - start_time) * 1000, 1)

                    # Rough token & cost estimate for optional eval reporting
                    input_tokens = max(1, len(prompt) // 4)
                    output_tokens = max(1, len(output_text) // 4)
                    est_cost_usd = round((input_tokens * 0.15 + output_tokens * 0.60) / 1_000_000, 6)

                    return {
                        "text": output_text,
                        "model_used": model_name,
                        "key_label": key_label,
                        "latency_ms": total_ms,
                        "est_cost_usd": est_cost_usd,
                        "attempts": attempts,
                        "error": None,
                    }
                except Exception as exc:
                    attempt_ms = round((time.perf_counter() - attempt_start) * 1000, 1)
                    attempts.append({
                        "model": model_name,
                        "key": key_label,
                        "status": "failed",
                        "latency_ms": attempt_ms,
                        "reason": str(exc)[:180],
                    })

        total_ms = round((time.perf_counter() - start_time) * 1000, 1)
        return {
            "text": "",
            "model_used": None,
            "key_label": None,
            "latency_ms": total_ms,
            "est_cost_usd": 0.0,
            "attempts": attempts,
            "error": "All configured Gemini models and API keys failed.",
        }