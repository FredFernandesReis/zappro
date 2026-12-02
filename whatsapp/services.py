"""
Serviço de comunicação com Baileys e Meta WhatsApp Cloud API.
"""

import logging
import re
import time

import requests
from django.conf import settings

logger = logging.getLogger(__name__)


class WhatsAppService:
    """Cliente unificado para os provedores WhatsApp."""

    def __init__(self):
        self.base_url = settings.WHATSAPP_SERVICE_URL
        self.secret = settings.WHATSAPP_SERVICE_SECRET
        self.headers = {
            "Content-Type": "application/json",
            "X-API-Secret": self.secret,
        }

    def _request(self, method, endpoint, data=None, timeout=30):
        """Executa requisição ao serviço Node.js/Baileys."""
        url = f"{self.base_url}{endpoint}"

        try:
            response = requests.request(
                method, url, json=data, headers=self.headers, timeout=timeout
            )
            try:
                payload = response.json()
            except ValueError:
                payload = {"success": False, "error": response.text[:200]}

            if response.status_code >= 400:
                logger.error(
                    "WhatsApp service %s %s -> %s: %s",
                    method, endpoint, response.status_code, payload,
                )
                return {
                    "success": False,
                    "error": payload.get("error") or f"HTTP {response.status_code}",
                }

            return payload

        except requests.exceptions.ConnectionError:
            logger.error("Serviço WhatsApp indisponível em %s", url)
            return {
                "success": False,
                "error": "Serviço WhatsApp indisponível. Verifique se o Node.js está rodando.",
            }
        except requests.exceptions.RequestException as exc:
            logger.error("Erro na requisição WhatsApp: %s", exc)
            return {"success": False, "error": str(exc)}

    def connect(self, user_id):
        """Inicia conexão Baileys e gera QR Code."""
        return self._request("POST", "/connect", {"userId": user_id})

    def disconnect(self, user_id):
        """Desconecta sessão Baileys."""
        return self._request("POST", "/disconnect", {"userId": user_id})

    def get_status(self, user_id):
        """Obtém status da conexão Baileys."""
        return self._request("GET", f"/status/{user_id}", timeout=5)

    def _send_meta_message(
        self, user_id, phone, message, delay_seconds=0, audio_path=""
    ):
        """Envia mensagem de texto pela Meta Cloud API."""
        from .models import WhatsAppConnection

        try:
            connection = WhatsAppConnection.objects.select_related("user").get(
                user_id=user_id
            )
        except WhatsAppConnection.DoesNotExist:
            return {"success": False, "error": "Conexão WhatsApp não encontrada."}

        if connection.provider != "meta_cloud_api":
            return {"success": False, "error": "Provedor Meta não selecionado."}

        if not connection.meta_phone_number_id:
            return {"success": False, "error": "Phone Number ID da Meta não configurado."}

        try:
            token = connection.get_meta_access_token()
        except ValueError as exc:
            logger.error("Erro ao obter credencial Meta do usuário %s: %s", user_id, exc)
            return {"success": False, "error": str(exc)}

        if not token:
            return {"success": False, "error": "Token de acesso da Meta não configurado."}

        api_version = getattr(settings, "META_GRAPH_API_VERSION", "")
        if not api_version:
            return {
                "success": False,
                "error": "Configure META_GRAPH_API_VERSION no arquivo .env.",
            }

        if audio_path:
            return {
                "success": False,
                "error": (
                    "O envio de áudio pela Meta ainda não está disponível. "
                    "O áudio não foi enviado."
                ),
            }

        message = (message or "").strip()
        if not message:
            return {"success": False, "error": "A mensagem está vazia."}

        phone = re.sub(r"\D", "", str(phone or ""))
        if not phone:
            return {"success": False, "error": "Número de destino inválido."}

        delay = max(int(delay_seconds or 0), 0)
        if delay:
            time.sleep(min(delay, 30))

        url = (
            f"https://graph.facebook.com/{api_version}/"
            f"{connection.meta_phone_number_id}/messages"
        )

        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": phone,
            "type": "text",
            "text": {
                "preview_url": False,
                "body": message,
            },
        }

        try:
            response = requests.post(
                url,
                json=payload,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
                timeout=30,
            )

            try:
                data = response.json()
            except ValueError:
                data = {}

            if response.status_code >= 400:
                error_data = data.get("error", {})
                error_message = error_data.get("message", "Erro ao enviar mensagem pela Meta.")
                error_code = error_data.get("code")

                logger.error(
                    "Meta Cloud API erro para usuário %s: HTTP %s, código %s",
                    user_id, response.status_code, error_code,
                )
                return {"success": False, "error": error_message}

            messages = data.get("messages") or []
            message_id = messages[0].get("id") if messages else None

            if not message_id:
                return {
                    "success": False,
                    "error": "A Meta não confirmou o envio da mensagem.",
                }

            return {
                "success": True,
                "messageId": message_id,
                "provider": "meta_cloud_api",
            }

        except requests.exceptions.RequestException:
            logger.exception("Falha de comunicação com a Meta para usuário %s", user_id)
            return {
                "success": False,
                "error": "Não foi possível comunicar com a API oficial da Meta.",
            }

    def send_message(
        self,
        user_id,
        phone,
        message,
        jid=None,
        delay_seconds=0,
        show_typing=False,
        audio_path="",
    ):
        """Seleciona automaticamente o provedor de envio do usuário."""
        from .models import WhatsAppConnection

        try:
            connection = WhatsAppConnection.objects.only(
                "provider"
            ).get(user_id=user_id)
        except WhatsAppConnection.DoesNotExist:
            return {"success": False, "error": "Conexão WhatsApp não encontrada."}

        if connection.provider == "meta_cloud_api":
            return self._send_meta_message(
                user_id=user_id,
                phone=phone,
                message=message,
                delay_seconds=delay_seconds,
                audio_path=audio_path,
            )

        delay = max(int(delay_seconds or 0), 0)
        payload = {
            "userId": user_id,
            "phone": phone,
            "message": message or "",
            "delaySeconds": delay,
            "showTyping": bool(show_typing),
        }

        if jid:
            payload["jid"] = jid
        if audio_path:
            payload["audioPath"] = audio_path
            payload["audioPtt"] = True

        timeout = max(45, delay + 35)
        return self._request("POST", "/send", payload, timeout=timeout)
