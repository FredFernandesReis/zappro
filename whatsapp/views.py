"""
Views de conexÃ£o WhatsApp e webhook de mensagens.
"""

import hmac
import json
import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from django.contrib.auth.models import User

from .message_handler import MessageHandler
from .models import WhatsAppConnection
from .services import WhatsAppService

logger = logging.getLogger(__name__)


@login_required
def connection_view(request):
    """P?gina de conex?o WhatsApp com suporte a Baileys e Meta Cloud API."""
    connection, _ = WhatsAppConnection.objects.get_or_create(user=request.user)
    service = WhatsAppService()

    if request.method == "POST":
        action = request.POST.get("action")

        if connection.provider == "meta_cloud_api":
            if action == "connect":
                configurada = bool(
                    connection.meta_phone_number_id
                    and connection.meta_waba_id
                    and connection.has_meta_access_token
                )

                if configurada:
                    connection.status = "conectando"
                    connection.qr_code = ""
                    connection.save()
                    messages.info(
                        request,
                        "Credenciais da Meta cadastradas. A conex?o ser? "
                        "confirmada quando a integra??o receber um evento "
                        "v?lido do WhatsApp."
                    )
                else:
                    messages.error(
                        request,
                        "A conex?o oficial ainda n?o est? configurada. "
                        "Solicite ao administrador o cadastro das credenciais da Meta."
                    )

            elif action == "disconnect":
                connection.status = "desconectado"
                connection.qr_code = ""
                connection.save()
                messages.success(
                    request,
                    "Status local da conex?o atualizado. As credenciais da Meta "
                    "foram preservadas no painel administrativo."
                )

            return redirect("whatsapp:connection")

        if action == "connect":
            result = service.connect(request.user.id)
            if result.get("success"):
                connection.status = "aguardando_qr"
                if result.get("qrCode"):
                    connection.qr_code = result["qrCode"]
                connection.save()
                messages.info(request, "Escaneie o QR Code com seu WhatsApp.")
            else:
                messages.error(request, result.get("error", "Erro ao conectar."))

        elif action == "disconnect":
            result = service.disconnect(request.user.id)
            connection.status = "desconectado"
            connection.qr_code = ""
            connection.numero_telefone = ""
            connection.save()
            messages.success(request, "WhatsApp desconectado com sucesso.")

        return redirect("whatsapp:connection")

    if connection.provider == "meta_cloud_api":
        if connection.meta_display_phone_number:
            connection.numero_telefone = connection.meta_display_phone_number
            connection.save(update_fields=["numero_telefone", "atualizado_em"])
    else:
        status_result = service.get_status(request.user.id)
        if status_result.get("success"):
            connection.status = status_result.get("status", connection.status)
            if connection.status == "conectado":
                connection.conectado_em = connection.conectado_em or timezone.now()
                connection.qr_code = ""
            if status_result.get("qrCode"):
                connection.qr_code = status_result["qrCode"]
            if status_result.get("phone"):
                connection.numero_telefone = status_result["phone"]
            connection.save()

    return render(request, "whatsapp/connection.html", {
        "connection": connection,
    })


@login_required
def status_api(request):
    """API JSON para polling do status da conex?o."""
    connection, _ = WhatsAppConnection.objects.get_or_create(user=request.user)

    if connection.provider == "meta_cloud_api":
        phone = (
            connection.meta_display_phone_number
            or connection.numero_telefone
        )
        return JsonResponse({
            "status": connection.status,
            "status_display": connection.get_status_display(),
            "qr_code": "",
            "phone": phone,
            "provider": connection.provider,
        })

    service = WhatsAppService()
    result = service.get_status(request.user.id)

    if result.get("success"):
        connection.status = result.get("status", connection.status)
        if connection.status == "conectado":
            connection.conectado_em = connection.conectado_em or timezone.now()
            connection.qr_code = ""
        if result.get("qrCode"):
            connection.qr_code = result["qrCode"]
        if result.get("phone"):
            connection.numero_telefone = result["phone"]
        connection.save()
    elif connection.status == "conectado":
        connection.status = "desconectado"
        connection.save(update_fields=["status", "atualizado_em"])

    return JsonResponse({
        "status": connection.status,
        "status_display": connection.get_status_display(),
        "qr_code": connection.qr_code,
        "phone": connection.numero_telefone,
        "provider": connection.provider,
    })


@csrf_exempt
@require_POST
def webhook_view(request):
    """
    Webhook recebido do serviÃ§o Baileys.
    Processa mensagens recebidas e atualiza status de conexÃ£o.
    """
    # Valida secret
    secret = request.headers.get("X-API-Secret", "")
    if not hmac.compare_digest(secret, settings.WHATSAPP_SERVICE_SECRET):
        return JsonResponse({"error": "Unauthorized"}, status=401)

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON"}, status=400)

    event_type = data.get("type")
    user_id = data.get("userId")

    try:
        user = User.objects.get(pk=user_id)
    except User.DoesNotExist:
        return JsonResponse({"error": "User not found"}, status=404)

    connection, _ = WhatsAppConnection.objects.get_or_create(user=user)

    if event_type == "connection.update":
        connection.status = data.get("status", connection.status)
        if connection.status == "conectado":
            connection.conectado_em = connection.conectado_em or timezone.now()
            connection.qr_code = ""
        if data.get("phone"):
            connection.numero_telefone = data["phone"]
        if data.get("qrCode"):
            connection.qr_code = data["qrCode"]
        connection.save()

    elif event_type == "message.received":
        telefone = data.get("from", "")
        conteudo = data.get("message", "")
        contato_nome = data.get("pushName", "")
        jid = data.get("jid", "")

        handler = MessageHandler(user)
        handler.process_incoming_message(telefone, conteudo, contato_nome, jid=jid)

    return JsonResponse({"success": True})

@csrf_exempt
def meta_webhook_view(request):
    """
    Webhook oficial da Meta.
    GET: validação inicial da assinatura do webhook.
    POST: recebimento de mensagens da Cloud API.
    """
    import hashlib
    import hmac

    from django.utils import timezone

    # Verificação inicial solicitada pela Meta
    if request.method == "GET":
        mode = request.GET.get("hub.mode", "")
        verify_token = request.GET.get("hub.verify_token", "")
        challenge = request.GET.get("hub.challenge", "")

        expected_token = getattr(settings, "META_WEBHOOK_VERIFY_TOKEN", "")

        if (
            mode == "subscribe"
            and expected_token
            and hmac.compare_digest(verify_token, expected_token)
        ):
            return HttpResponse(challenge, content_type="text/plain", status=200)

        return JsonResponse({"error": "Verification failed"}, status=403)

    if request.method != "POST":
        return JsonResponse({"error": "Method not allowed"}, status=405)

    # Validação obrigatória da assinatura enviada pela Meta
    app_secret = getattr(settings, "META_APP_SECRET", "")
    signature = request.headers.get("X-Hub-Signature-256", "")

    if not app_secret:
        logger.error("META_APP_SECRET não configurado.")
        return JsonResponse({"error": "Webhook not configured"}, status=503)

    expected_signature = "sha256=" + hmac.new(
        app_secret.encode("utf-8"),
        request.body,
        hashlib.sha256,
    ).hexdigest()

    if not signature or not hmac.compare_digest(
        signature, expected_signature
    ):
        logger.warning("Webhook Meta rejeitado: assinatura inválida.")
        return JsonResponse({"error": "Invalid signature"}, status=401)

    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"error": "Invalid JSON"}, status=400)

    if data.get("object") != "whatsapp_business_account":
        return JsonResponse({"success": True})

    for entry in data.get("entry", []):
        for change in entry.get("changes", []):
            if change.get("field") != "messages":
                continue

            value = change.get("value", {})
            metadata = value.get("metadata", {})
            phone_number_id = metadata.get("phone_number_id", "")

            if not phone_number_id:
                continue

            connection = (
                WhatsAppConnection.objects
                .select_related("user")
                .filter(
                    meta_phone_number_id=phone_number_id,
                    provider="meta_cloud_api",
                )
                .first()
            )

            if not connection:
                logger.warning(
                    "Webhook Meta recebido para Phone Number ID não cadastrado."
                )
                continue

            display_phone = metadata.get("display_phone_number", "")
            if display_phone:
                connection.meta_display_phone_number = display_phone
                connection.numero_telefone = display_phone

            connection.status = "conectado"
            connection.meta_connected_at = (
                connection.meta_connected_at or timezone.now()
            )
            connection.conectado_em = connection.conectado_em or timezone.now()
            connection.save()

            contacts = {
                contact.get("wa_id", ""): (
                    contact.get("profile", {}).get("name", "")
                )
                for contact in value.get("contacts", [])
            }

            for message in value.get("messages", []):
                sender = message.get("from", "")
                message_type = message.get("type", "")
                content = ""

                if message_type == "text":
                    content = message.get("text", {}).get("body", "")

                elif message_type == "button":
                    content = message.get("button", {}).get("text", "")

                elif message_type == "interactive":
                    interactive = message.get("interactive", {})
                    button_reply = interactive.get("button_reply", {})
                    list_reply = interactive.get("list_reply", {})
                    content = (
                        button_reply.get("title")
                        or list_reply.get("title")
                        or ""
                    )

                if not sender or not content:
                    continue

                try:
                    handler = MessageHandler(connection.user)
                    handler.process_incoming_message(
                        sender,
                        content,
                        contacts.get(sender, ""),
                    )
                except Exception:
                    logger.exception(
                        "Erro ao processar mensagem recebida pela Meta "
                        "para usuário %s.",
                        connection.user_id,
                    )

    return JsonResponse({"success": True})
