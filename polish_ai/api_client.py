import json
import requests
from typing import List, Dict, Tuple, Optional

from polish_ai.config import BUILT_IN

DEFAULT_POPULAR_MODELS = [
    # Top OpenRouter / OpenAI models
    "openai/gpt-4o-mini",
    "openai/gpt-4o",
    "google/gemini-4-hydrogen",
    "google/gemini-3.8-flash",
    "anthropic/claude-sonnet-5.6",
    "anthropic/claude-haiku-5.5",
    "meta-llama/llama-3.3-70b-instruct",
    "deepseek/deepseek-chat",
    "mistralai/mistral-large-4-0",
    "qwen/qwen-2.5-72b-instruct",
    # Direct OpenAI / Local models
    "gpt-4o-mini",
    "gpt-4o",
    "gpt-3.5-turbo"
]

# Small models follow orders they find in the text, and drop list marks, unless it is clearly marked
_MARKED_RULE = ("\n- The text is between <text> and </text>. Keep its list marks, line breaks and symbols."
                " Do not return the <text> tags.")


class APIClient:
    def __init__(self, base_url: str = "https://openrouter.ai/api/v1", api_key: str = ""):
        self.base_url = self._normalize_base_url(base_url)
        self.api_key = self._clean_api_key(api_key)
        self.local = None  # A LocalAI, used when the address is BUILT_IN
        self.local_model = ""
        self.read_seconds = 60.0
        self.mark_text = False  # Put <text> around the text
        self._session = requests.Session()  # Keeps the connection open, so later requests start faster

    def update(self, base_url: str, api_key: str):
        self.base_url = self._normalize_base_url(base_url)
        self.api_key = self._clean_api_key(api_key)

    @staticmethod
    def _clean_api_key(key: str) -> str:
        key = key.strip().strip('"').strip("'")
        if key.lower().startswith("bearer "):
            key = key[7:].strip()
        return key

    @staticmethod
    def _normalize_base_url(url: str) -> str:
        url = url.strip()
        if not url:
            return "https://openrouter.ai/api/v1"
        if url == BUILT_IN:
            return url

        # If user accidentally included endpoint paths
        for suffix in ["/chat/completions", "/models", "/completions"]:
            if url.endswith(suffix):
                url = url[:-len(suffix)]

        while url.endswith("/"):
            url = url[:-1]

        if not url.startswith("http://") and not url.startswith("https://"):
            if "localhost" in url or "127.0.0.1" in url:
                url = f"http://{url}"
            else:
                url = f"https://{url}"

        return url

    def get_headers(self) -> Dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "PolishAI-Desktop/1.0"
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        if "openrouter.ai" in self.base_url:
            headers["HTTP-Referer"] = "https://github.com/cantmzl/polish-ai"
            headers["X-Title"] = "Polish AI Desktop"
        return headers

    def test_connection_and_fetch_models(self) -> Tuple[bool, str, List[str]]:
        """
        Tests the endpoint and fetches available models.
        Returns: (success: bool, message: str, models: List[str])
        """
        models_url = f"{self.base_url}/models"
        headers = self.get_headers()

        try:
            if "openrouter.ai" in self.base_url and self.api_key:
                # OpenRouter shows its model list to anyone, so the key needs its own check
                if self._session.get(f"{self.base_url}/key", headers=headers, timeout=(5.0, 15.0)).status_code == 401:
                    return False, "OpenRouter does not accept this key. Check that you copied all of it.", []
            # 5s to establish connection, 15s to read response
            resp = self._session.get(models_url, headers=headers, timeout=(5.0, 15.0))
            if resp.status_code == 401:
                return False, "Authentication Failed (401): Please verify your API Key.", []
            if resp.status_code == 403:
                return False, "Forbidden (403): Access denied. Check API Key permissions.", []
            if resp.status_code == 404:
                return True, "Endpoint /models not found (404). Server connected; use Model Override.", DEFAULT_POPULAR_MODELS
            if resp.status_code != 200:
                err_text = resp.text[:180].replace("\n", " ")
                return False, f"Server returned status {resp.status_code}: {err_text}", []

            try:
                data = resp.json()
            except Exception:
                return True, "Connected, but response was not JSON. Using recommended defaults.", DEFAULT_POPULAR_MODELS

            models_data = data.get("data", [])
            model_ids = []

            if isinstance(models_data, list):
                for item in models_data:
                    if isinstance(item, dict) and "id" in item:
                        model_ids.append(item["id"])
                    elif isinstance(item, str):
                        model_ids.append(item)

            model_ids.sort()
            if not model_ids:
                return True, "Connected! No model list returned, using defaults.", DEFAULT_POPULAR_MODELS

            return True, f"Connected! Found {len(model_ids)} models.", model_ids

        except requests.exceptions.ConnectTimeout:
            return False, f"Connection timed out (5s) reaching {self.base_url}.", []
        except requests.exceptions.ReadTimeout:
            return False, "Server responded too slowly (read timeout 15s).", []
        except requests.exceptions.SSLError:
            return False, "SSL certificate verification failed. If local server, use http:// instead.", []
        except requests.exceptions.ConnectionError:
            return False, f"Could not reach {self.base_url}. Verify your URL and internet connection.", []
        except Exception as e:
            return False, f"Connection error: {str(e)[:120]}", []

    def polish(
        self,
        text: str,
        model: str,
        system_prompt: str,
        temperature: float = 0.3,
        max_tokens: int = 4096
    ) -> Tuple[bool, str]:
        """
        Calls the /chat/completions endpoint.
        Returns: (success: bool, polished_text_or_error: str)
        """
        if self.base_url == BUILT_IN:
            if self.local is None:
                return False, "The AI on this PC is not available."
            return self.local.polish(text, self.local_model, system_prompt, temperature, max_tokens)

        if not self.api_key and "localhost" not in self.base_url and "127.0.0.1" not in self.base_url:
            return False, "API Key is required. Please set your API Key in Settings."

        if not text or not text.strip():
            return False, "No text provided to polish."

        endpoint = f"{self.base_url}/chat/completions"
        headers = self.get_headers()

        content = text
        if self.mark_text:
            system_prompt += _MARKED_RULE
            content = f"<text>\n{text}\n</text>"
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": content}
            ],
            "temperature": temperature,
            "max_tokens": max(max_tokens, min(len(text), 16000))  # Long texts need room for a long answer
        }

        try:
            resp = self._session.post(endpoint, headers=headers, json=payload, timeout=(5.0, self.read_seconds))
            if resp.status_code == 401:
                return False, "Authentication Failed (401): Invalid API Key."
            if resp.status_code == 429:
                return False, "Too many requests, or your AI account is out of credit (429)."
            if resp.status_code != 200:
                err_detail = resp.text
                try:
                    err_json = resp.json()
                    if "error" in err_json:
                        err_detail = err_json["error"].get("message", err_detail)
                except Exception:
                    pass
                return False, f"API Error ({resp.status_code}): {err_detail[:250]}"

            data = resp.json()
            choices = data.get("choices", [])
            if not choices:
                return False, "API returned empty response choices."

            if choices[0].get("finish_reason") == "length":
                return False, "The answer was cut off because the text is too long. Nothing was changed. Try a shorter piece."

            content = (choices[0].get("message") or {}).get("content") or ""
            if self.mark_text and "<text>" not in text and "</text>" not in text:
                content = content.replace("<text>", "").replace("</text>", "")
            cleaned = self._clean_answer(content, text)
            if not cleaned.strip():
                return False, "The AI returned an empty answer. Nothing was changed."

            return True, cleaned

        except requests.exceptions.ConnectTimeout:
            return False, "Connection timed out reaching API endpoint."
        except requests.exceptions.ReadTimeout:
            return False, "The AI took too long to answer. Try again, or pick a faster model."
        except requests.exceptions.ConnectionError:
            return False, "Network connection error. Check your internet connection."
        except Exception as e:
            return False, f"Unexpected error: {str(e)[:150]}"

    @staticmethod
    def _clean_answer(content: str, source: str) -> str:
        """Removes wrappers the model added, and keeps the source's outer spaces and line breaks."""
        core = source.strip()
        cleaned = content.strip()
        if cleaned.startswith("```") and cleaned.endswith("```") and not core.startswith("```"):
            lines = cleaned.splitlines()
            if len(lines) >= 3:
                cleaned = "\n".join(lines[1:-1]).strip()
        elif len(cleaned) > 1 and (cleaned[0], cleaned[-1]) in (('"', '"'), ("\u201c", "\u201d")):
            if not core.startswith(('"', "\u201c")):
                cleaned = cleaned[1:-1].strip()
        if not cleaned:
            return ""
        lead = source[:len(source) - len(source.lstrip())]
        tail = source[len(source.rstrip()):]
        return lead + cleaned + tail
