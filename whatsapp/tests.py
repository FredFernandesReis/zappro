import hashlib
import hmac
import json

from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from autorespostas.models import AutoResposta, ConfiguracaoBoasVindas
from subscriptions.models import Plan, Subscription

from .message_handler import MessageHandler
from .models import Mensagem, WhatsAppConnection


class MessageHandlerProtectionTests(TestCase):
    def setUp(self):
        self.plan = Plan.objects.create(
            nome="Mensal",
            slug="basico",
            max_respostas=0,
            permite_horario=True,
            permite_boas_vindas=True,
            preco_mensal=Decimal("29.90"),
            ativo=True,
        )
        self.user = User.objects.create_user("cliente", password="teste123")
        Subscription.objects.update_or_create(
            user=self.user,
            defaults={
                "plan": self.plan,
                "status": "ativo",
                "data_vencimento": timezone.localdate() + timedelta(days=30),
            },
        )
        self.handler = MessageHandler(self.user)

    def test_keyword_accepts_number_and_text_aliases(self):
        AutoResposta.objects.create(
            user=self.user,
            palavra_chave="1 | preço",
            resposta="O corte custa R$ 45.",
        )

        self.assertEqual(
            self.handler._buscar_resposta_palavra_chave("1"),
            "O corte custa R$ 45.",
        )
        self.assertEqual(
            self.handler._buscar_resposta_palavra_chave("Qual é o preço?"),
            "O corte custa R$ 45.",
        )
        self.assertEqual(
            self.handler._buscar_resposta_palavra_chave("Quais são os preços?"),
            "O corte custa R$ 45.",
        )
        self.assertIsNone(
            self.handler._buscar_resposta_palavra_chave("Meu telefone é 31999999999")
        )

    def test_prefers_longer_keyword_over_number_one(self):
        AutoResposta.objects.create(
            user=self.user,
            palavra_chave="1 | preço",
            resposta="Tabela de preços",
        )
        AutoResposta.objects.create(
            user=self.user,
            palavra_chave="11 | combo",
            resposta="Combo promocional",
        )

        self.assertEqual(
            self.handler._buscar_resposta_palavra_chave("11"),
            "Combo promocional",
        )
        self.assertEqual(
            self.handler._buscar_resposta_palavra_chave("preço??"),
            "Tabela de preços",
        )

    @override_settings(AUTORESPOSTA_COOLDOWN_CONTATO_SEGUNDOS=15)
    def test_allows_keyword_right_after_welcome(self):
        Mensagem.objects.create(
            user=self.user,
            direcao="enviada",
            conteudo="Olá! Digite 1 para preços.",
            telefone_destino="5531999999999",
            tipo_resposta="boas_vindas",
        )

        permitido, motivo = self.handler._pode_enviar_autoresposta(
            "5531999999999",
            "O corte custa R$ 45.",
            tipo_resposta="palavra_chave",
        )

        self.assertTrue(permitido, motivo)

    @override_settings(AUTORESPOSTA_COOLDOWN_CONTATO_SEGUNDOS=15)
    def test_blocks_burst_for_same_contact(self):
        Mensagem.objects.create(
            user=self.user,
            direcao="enviada",
            conteudo="Resposta anterior",
            telefone_destino="5531999999999",
            tipo_resposta="palavra_chave",
        )

        permitido, motivo = self.handler._pode_enviar_autoresposta(
            "5531999999999", "Outra resposta"
        )

        self.assertFalse(permitido)
        self.assertIn("cooldown", motivo)

    @override_settings(
        AUTORESPOSTA_COOLDOWN_CONTATO_SEGUNDOS=0,
        AUTORESPOSTA_REPETIDA_INTERVALO_MINUTOS=5,
    )
    def test_blocks_repeated_response(self):
        Mensagem.objects.create(
            user=self.user,
            direcao="enviada",
            conteudo="Nosso horário é de 9h às 18h.",
            telefone_destino="5531888888888",
            tipo_resposta="palavra_chave",
        )

        permitido, motivo = self.handler._pode_enviar_autoresposta(
            "5531888888888", "Nosso horário é de 9h às 18h."
        )

        self.assertFalse(permitido)
        self.assertIn("repetida", motivo)


class WelcomeAudioOnlyTests(TestCase):
    def setUp(self):
        plan = Plan.objects.create(
            nome="Mensal",
            slug="basico",
            max_respostas=0,
            permite_horario=True,
            permite_boas_vindas=True,
            preco_mensal=Decimal("29.90"),
            ativo=True,
        )
        self.user = User.objects.create_user("soaudio", password="teste123")
        Subscription.objects.update_or_create(
            user=self.user,
            defaults={
                "plan": plan,
                "status": "ativo",
                "data_vencimento": timezone.localdate() + timedelta(days=30),
            },
        )
        self.config = ConfiguracaoBoasVindas.objects.create(
            user=self.user,
            ativo=True,
            mensagem="",
            mensagem_2="",
            mensagem_3="",
        )
        self.config.audio.save(
            "welcome.webm",
            SimpleUploadedFile("welcome.webm", b"\x00" * 80, content_type="audio/webm"),
            save=True,
        )
        self.config.refresh_from_db()
        self.user = User.objects.select_related("config_boas_vindas").get(pk=self.user.pk)
        self.handler = MessageHandler(self.user)
        self.assertTrue(self.user.config_boas_vindas.tem_conteudo())

    def test_envia_apenas_audio_quando_nao_ha_texto(self):
        precisa, texto, audio = self.handler._precisa_boas_vindas("5531988887777")
        self.assertTrue(precisa)
        self.assertEqual(texto, "")
        self.assertTrue(audio)

        with patch.object(
            self.handler.whatsapp_service,
            "send_message",
            return_value={"success": True, "messageId": "abc123"},
        ) as mock_send:
            enviada = self.handler.process_incoming_message("5531988887777", "oi")

        self.assertEqual(enviada, "[audio]")
        self.assertEqual(mock_send.call_count, 1)
        self.assertTrue(mock_send.call_args.kwargs.get("audio_path"))
        self.assertEqual(mock_send.call_args.args[2], "")


class ConnectionAlertTests(TestCase):
    def setUp(self):
        plan = Plan.objects.create(
            nome="Mensal",
            slug="basico",
            max_respostas=0,
            permite_horario=True,
            permite_boas_vindas=True,
            preco_mensal=Decimal("29.90"),
            ativo=True,
        )
        self.user = User.objects.create_user("alerta", password="teste123")
        Subscription.objects.update_or_create(
            user=self.user,
            defaults={
                "plan": plan,
                "status": "ativo",
                "data_vencimento": timezone.localdate() + timedelta(days=30),
            },
        )
        self.connection = WhatsAppConnection.objects.create(
            user=self.user,
            status="conectado",
            numero_telefone="5531999999999",
            conectado_em=timezone.now(),
        )
        self.client.force_login(self.user)

    @patch(
        "whatsapp.views.WhatsAppService.get_status",
        return_value={"success": False, "error": "indisponível"},
    )
    def test_status_indisponivel_marca_conexao_como_desconectada(self, _mock_status):
        response = self.client.get(reverse("whatsapp:status"))

        self.assertEqual(response.status_code, 200)
        self.connection.refresh_from_db()
        self.assertEqual(self.connection.status, "desconectado")

    def test_dashboard_exibe_alerta_para_conexao_perdida(self):
        self.connection.status = "desconectado"
        self.connection.save()

        response = self.client.get(reverse("dashboard:home"))

        self.assertContains(response, "Seu WhatsApp está desconectado")
        self.assertContains(response, "Reconectar agora")



@override_settings(
    META_APP_SECRET="segredo-de-teste",
    META_WEBHOOK_VERIFY_TOKEN="token-de-teste",
)
class MetaWebhookTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="meta_cliente",
            password="teste123",
        )
        self.connection = WhatsAppConnection.objects.create(
            user=self.user,
            provider="meta_cloud_api",
            meta_phone_number_id="123456789",
            status="desconectado",
        )

    def test_get_verificacao_retorna_challenge_em_texto_puro(self):
        response = self.client.get(
            reverse("whatsapp:meta_webhook"),
            {
                "hub.mode": "subscribe",
                "hub.verify_token": "token-de-teste",
                "hub.challenge": "desafio-123",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"desafio-123")
        self.assertEqual(response["Content-Type"], "text/plain")

    def test_get_recusa_token_incorreto(self):
        response = self.client.get(
            reverse("whatsapp:meta_webhook"),
            {
                "hub.mode": "subscribe",
                "hub.verify_token": "token-incorreto",
                "hub.challenge": "desafio-123",
            },
        )

        self.assertEqual(response.status_code, 403)

    def test_post_recusa_assinatura_invalida(self):
        response = self.client.post(
            reverse("whatsapp:meta_webhook"),
            data=b'{"object":"whatsapp_business_account"}',
            content_type="application/json",
            HTTP_X_HUB_SIGNATURE_256="sha256=assinatura-invalida",
        )

        self.assertEqual(response.status_code, 401)

    def test_post_com_assinatura_valida_processa_mensagem(self):
        payload = {
            "object": "whatsapp_business_account",
            "entry": [{
                "changes": [{
                    "field": "messages",
                    "value": {
                        "metadata": {
                            "phone_number_id": "123456789",
                            "display_phone_number": "5531999999999",
                        },
                        "contacts": [{
                            "wa_id": "5531888887777",
                            "profile": {"name": "Contato Teste"},
                        }],
                        "messages": [{
                            "from": "5531888887777",
                            "type": "text",
                            "text": {"body": "Ol?"},
                        }],
                    },
                }],
            }],
        }

        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        signature = "sha256=" + hmac.new(
            b"segredo-de-teste",
            body,
            hashlib.sha256,
        ).hexdigest()

        with patch("whatsapp.views.MessageHandler") as mock_handler:
            response = self.client.post(
                reverse("whatsapp:meta_webhook"),
                data=body,
                content_type="application/json",
                HTTP_X_HUB_SIGNATURE_256=signature,
            )

        self.assertEqual(response.status_code, 200)
        mock_handler.assert_called_once_with(self.user)
        mock_handler.return_value.process_incoming_message.assert_called_once_with(
            "5531888887777",
            "Ol?",
            "Contato Teste",
        )

        self.connection.refresh_from_db()
        self.assertEqual(self.connection.status, "conectado")


@override_settings(
    WHATSAPP_TOKEN_ENCRYPTION_KEY="",
    META_GRAPH_API_VERSION="v23.0",
)
class MetaSendMessageTests(TestCase):
    def setUp(self):
        from cryptography.fernet import Fernet
        from django.test import override_settings

        self.key = Fernet.generate_key().decode()
        self.settings_override = override_settings(
            WHATSAPP_TOKEN_ENCRYPTION_KEY=self.key,
            META_GRAPH_API_VERSION="v23.0",
        )
        self.settings_override.enable()

        self.addCleanup(self.settings_override.disable)

        self.user = User.objects.create_user(
            username="meta_envio",
            password="teste123",
        )
        self.connection = WhatsAppConnection.objects.create(
            user=self.user,
            provider="meta_cloud_api",
            meta_phone_number_id="123456789",
        )
        self.connection.set_meta_access_token("token-secreto-teste")
        self.connection.save()

        from .services import WhatsAppService
        self.service = WhatsAppService()

    def test_token_fica_criptografado_no_banco(self):
        self.connection.refresh_from_db()

        self.assertNotIn(
            "token-secreto-teste",
            self.connection.meta_access_token_encrypted,
        )
        self.assertEqual(
            self.connection.get_meta_access_token(),
            "token-secreto-teste",
        )

    @patch("whatsapp.services.requests.post")
    def test_envia_texto_pela_meta(self, mock_post):
        mock_post.return_value.status_code = 200
        mock_post.return_value.json.return_value = {
            "messages": [{"id": "wamid.teste123"}]
        }

        result = self.service.send_message(
            self.user.id,
            "5531999999999",
            "Ol?, tudo bem?",
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["messageId"], "wamid.teste123")
        self.assertEqual(result["provider"], "meta_cloud_api")

        args, kwargs = mock_post.call_args
        self.assertIn(
            "/v23.0/123456789/messages",
            args[0],
        )
        self.assertEqual(
            kwargs["headers"]["Authorization"],
            "Bearer token-secreto-teste",
        )
        self.assertEqual(kwargs["json"]["to"], "5531999999999")
        self.assertEqual(kwargs["json"]["text"]["body"], "Ol?, tudo bem?")

    @patch("whatsapp.services.requests.post")
    def test_retorna_erro_da_meta(self, mock_post):
        mock_post.return_value.status_code = 400
        mock_post.return_value.json.return_value = {
            "error": {
                "message": "Invalid parameter",
                "code": 100,
            }
        }

        result = self.service.send_message(
            self.user.id,
            "5531999999999",
            "Teste",
        )

        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Invalid parameter")

    @patch("whatsapp.services.requests.post")
    def test_audio_nao_e_marcado_como_enviado(self, mock_post):
        result = self.service.send_message(
            self.user.id,
            "5531999999999",
            "",
            audio_path="audio-teste.webm",
        )

        self.assertFalse(result["success"])
        self.assertIn("meta", result["error"].lower())
        mock_post.assert_not_called()
