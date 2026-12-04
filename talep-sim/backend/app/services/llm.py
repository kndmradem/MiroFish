"""OpenAI uyumlu sohbet uç noktası için JSON odaklı ince istemci (marka profili, öneriler).

Yerel Ollama/Qwen, bulut LLM ya da MiroFish ile aynı LLM_* ayarları kullanılabilir.
"""
import json
import re
from typing import Optional

import httpx


class LLMError(RuntimeError):
    pass


class KaliciLLMError(LLMError):
    """Tekrar denemekle düzelmeyen hata (anahtar, kredi, yetki). Kullanıcıya olduğu gibi gösterilir."""


def http_error_text(resp: httpx.Response) -> str:
    """Sunucunun cevap gövdesini de içeren hata metni (Ollama 400'ün nedenini gövdede yazar)."""
    return f"HTTP {resp.status_code} {resp.request.url}: {resp.text.strip()[:600] or '(boş cevap)'}"


def extract_json(text: str):
    """Cevabın içindeki ilk JSON nesnesini ya da dizisini çıkarır."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)  # düşünen modellerin izi
    match = re.search(r"(\{.*\}|\[.*\])", text, re.S)
    if not match:
        raise LLMError(f"Model JSON dönmedi: {text[:200]!r}")
    try:
        return json.loads(match.group(1))
    except ValueError as e:
        raise LLMError(f"Model geçersiz JSON döndü: {e}") from e


class LLMClient:
    def __init__(self, api_key: str, base_url: str, model: str,
                 client: Optional[httpx.AsyncClient] = None, timeout: float = 240):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.client = client or httpx.AsyncClient(timeout=timeout)

    async def chat_json(self, system: str, prompt: str, retries: int = 1):
        """JSON cevap ister; ayrıştırılamazsa `retries` kez daha sorar."""
        last: Optional[Exception] = None
        for _ in range(1 + retries):
            try:
                resp = await self.client.post(
                    f"{self.base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json={"model": self.model, "temperature": 0.2,
                          "response_format": {"type": "json_object"},
                          "messages": [{"role": "system", "content": system},
                                       {"role": "user", "content": prompt}]},
                )
                if resp.status_code >= 400:
                    raise LLMError(http_error_text(resp))
                return extract_json(resp.json()["choices"][0]["message"]["content"])
            except (httpx.HTTPError, KeyError, IndexError, LLMError, ValueError) as e:
                last = e if str(e) else LLMError(type(e).__name__)
                if isinstance(e, LLMError) and str(e).startswith("HTTP 4"):
                    break  # istemci hatası tekrarla düzelmez
        raise LLMError(f"LLM çağrısı başarısız: {last}") from last


class AnthropicClient:
    """Anthropic Messages API ile `chat_json` (yalnızca reklam metni gibi kısa yazım işleri için)."""

    URL = "https://api.anthropic.com/v1/messages"

    def __init__(self, api_key: str, model: str, client: Optional[httpx.AsyncClient] = None, timeout: float = 120):
        self.api_key, self.model = api_key, model
        self.client = client or httpx.AsyncClient(timeout=timeout)

    async def chat_json(self, system: str, prompt: str, retries: int = 1):
        last: Optional[Exception] = None
        for _ in range(1 + retries):
            try:
                resp = await self.client.post(
                    self.URL,
                    headers={"x-api-key": self.api_key, "anthropic-version": "2023-06-01",
                             "content-type": "application/json"},
                    json={"model": self.model, "max_tokens": 2000, "system": system + "\nYalnızca geçerli JSON döndür.",
                          "messages": [{"role": "user", "content": prompt}]},
                )
                if resp.status_code >= 400:
                    raise LLMError(http_error_text(resp))
                text = "".join(b.get("text", "") for b in resp.json().get("content", []) if b.get("type") == "text")
                return extract_json(text)
            except (httpx.HTTPError, KeyError, IndexError, LLMError, ValueError) as e:
                last = e if str(e) else LLMError(type(e).__name__)
                if isinstance(e, LLMError) and str(e).startswith("HTTP 4"):
                    break
        raise LLMError(f"LLM çağrısı başarısız: {last}") from last


class GeminiClient:
    """Google Gemini API (ücretli plan) ile `chat_json`. generateContent uç noktası kullanılır.

    Ücretli planda istek limiti yüksek olduğu için bilerek yavaşlatma yok; yalnızca geçici hatalarda (429, 500,
    503, zaman aşımı) üstel bekleme ile yeniden denenir. Model hesapta yoksa (404) `yedekler` sırayla denenir.
    Gemini 3/4 modellerinde sıcaklık varsayılanda bırakılır (Google'ın önerisi)."""

    URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    GECICI = {429, 500, 502, 503, 504}

    def __init__(self, api_key: str, model: str, yedekler: Optional[list] = None,
                 client: Optional[httpx.AsyncClient] = None, timeout: float = 600, deneme: int = 4,
                 bekleme: float = 2.0, max_token: int = 16384, min_aralik: float = 0.0):
        """`min_aralik`: iki istek arası en az saniye (ücretsiz katmanda dakikalık kota için; ücretli planda 0)."""
        self.api_key, self.model = api_key, model
        self.min_aralik, self._son = min_aralik, 0.0
        self.yedekler = [m for m in (yedekler or []) if m and m != model]
        self.client = client or httpx.AsyncClient(timeout=timeout)
        self.deneme, self.bekleme, self.max_token = deneme, bekleme, max_token

    def _govde(self, system: str, prompt: str) -> dict:
        return {"systemInstruction": {"parts": [{"text": system + "\nYalnızca geçerli JSON döndür."}]},
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": self.max_token}}

    @staticmethod
    def _retry_saniye(resp: httpx.Response, varsayilan: float) -> float:
        """429 gövdesindeki RetryInfo.retryDelay ("27s") varsa onu, yoksa varsayılanı döner (en çok 90 sn)."""
        try:
            for d in resp.json().get("error", {}).get("details", []) or []:
                if str(d.get("retryDelay", "")).endswith("s"):
                    return min(float(d["retryDelay"][:-1]), 90.0)
        except (ValueError, AttributeError):
            pass
        return min(varsayilan, 90.0)

    @staticmethod
    def _kalici_mesaj(resp: httpx.Response, model: str) -> str:
        try:
            g = resp.json().get("error", {}).get("message", "")
        except ValueError:
            g = resp.text[:300]
        if resp.status_code == 402:
            bas = ("Gemini 402 (ödeme gerekli): anahtarın bağlı olduğu faturalandırma hesabında kredi bitmiş. Ücretsiz "
                   "katman için faturalandırması olmayan bir projenin anahtarını kullanın ya da kredi yükleyin")
        elif resp.status_code in (401, 403):
            bas = "Gemini anahtarı geçersiz ya da bu modele yetkisi yok: STRATEJI_YAZAR_LLM_API_KEY'i kontrol edin"
        else:
            bas = "Gemini isteği reddetti"
        return f"{bas}. (HTTP {resp.status_code}, model {model}; Google: {g.strip()[:300]})"

    @staticmethod
    def _metin(j: dict) -> str:
        aday = (j.get("candidates") or [{}])[0]
        parcalar = (aday.get("content") or {}).get("parts") or []
        metin = "".join(p.get("text", "") for p in parcalar if not p.get("thought"))
        if not metin.strip():
            raise LLMError(f"Gemini boş cevap döndü (finishReason={aday.get('finishReason', '?')})")
        return metin

    async def chat_json(self, system: str, prompt: str, retries: int = 1):
        import asyncio
        last: Optional[Exception] = None
        modeller = [self.model, *self.yedekler]
        denenen: list = []
        for model in modeller:
            for i in range(self.deneme):
                try:
                    if self.min_aralik:
                        import time
                        bekle = self._son + self.min_aralik - time.monotonic()
                        if bekle > 0:
                            await asyncio.sleep(bekle)
                        self._son = time.monotonic()
                    resp = await self.client.post(self.URL.format(model=model),
                                                  headers={"x-goog-api-key": self.api_key,
                                                           "content-type": "application/json"},
                                                  json=self._govde(system, prompt))
                    if resp.status_code in (403, 404) and model != modeller[-1]:
                        # bu model hesapta yok ya da bu katmanda yetki yok: sıradaki yedek modele geç
                        last = KaliciLLMError(self._kalici_mesaj(resp, model))
                        denenen.append(f"{model} (HTTP {resp.status_code})")
                        break
                    if resp.status_code == 429 and self.min_aralik:   # ücretsiz kota doldu: Google'ın önerdiği kadar bekle
                        await asyncio.sleep(self._retry_saniye(resp, self.bekleme * 15 * (2 ** i)))
                    if resp.status_code in self.GECICI:
                        raise httpx.HTTPStatusError(http_error_text(resp), request=resp.request, response=resp)
                    if resp.status_code >= 400:     # 400/401/402/403: anahtar, kredi ya da istek hatası
                        on = f"Denenen modeller: {', '.join(denenen)}. " if denenen else ""
                        raise KaliciLLMError(on + self._kalici_mesaj(resp, model))
                    self.model = model
                    return extract_json(self._metin(resp.json()))
                except KaliciLLMError:
                    raise
                except LLMError as e:
                    last = e                           # bozuk/boş JSON: bir kez daha sor
                except (httpx.HTTPError, ValueError, KeyError, IndexError) as e:
                    last = e if str(e) else LLMError(type(e).__name__)
                if i < self.deneme - 1:
                    await asyncio.sleep(self.bekleme * (2 ** i))
        if isinstance(last, KaliciLLMError):
            raise last
        raise LLMError(f"Gemini çağrısı başarısız: {last}") from last
