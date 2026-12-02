"""
Models de conexão WhatsApp e mensagens.
Suporte a Baileys e Meta WhatsApp Cloud API.
"""

from django.conf import settings
from django.contrib.auth.models import User
from django.db import models
from cryptography.fernet import Fernet, InvalidToken


class WhatsAppConnection(models.Model):
    """Status e credenciais da conexão WhatsApp de cada usuário."""

    STATUS_CHOICES = [
        ("conectado", "Conectado"),
        ("desconectado", "Desconectado"),
        ("aguardando_qr", "Aguardando QR Code"),
        ("conectando", "Conectando"),
    ]

    PROVIDER_CHOICES = [
        ("baileys", "Baileys"),
        ("meta_cloud_api", "Meta Cloud API"),
    ]

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="whatsapp_connection"
    )

    provider = models.CharField(
        "Provedor WhatsApp",
        max_length=30,
        choices=PROVIDER_CHOICES,
        default="baileys",
    )

    status = models.CharField(
        "Status", max_length=20, choices=STATUS_CHOICES, default="desconectado"
    )

    numero_telefone = models.CharField("Número", max_length=20, blank=True)
    nome_perfil = models.CharField("Nome do Perfil", max_length=100, blank=True)
    qr_code = models.TextField("QR Code (base64)", blank=True)

    conectado_em = models.DateTimeField("Conectado em", null=True, blank=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    # Credenciais individuais da Meta para cada cliente
    meta_phone_number_id = models.CharField(
        "Meta Phone Number ID", max_length=100, blank=True
    )
    meta_waba_id = models.CharField(
        "Meta WhatsApp Business Account ID", max_length=100, blank=True
    )
    meta_display_phone_number = models.CharField(
        "Número conectado na Meta", max_length=30, blank=True
    )
    meta_access_token_encrypted = models.TextField(
        "Token Meta criptografado", blank=True, editable=False
    )
    meta_connected_at = models.DateTimeField(
        "Conectado à Meta em", null=True, blank=True
    )

    class Meta:
        verbose_name = "Conexão WhatsApp"
        verbose_name_plural = "Conexões WhatsApp"

    def __str__(self):
        return f"WhatsApp de {self.user.username} - {self.get_status_display()}"

    @property
    def session_path(self):
        """Caminho da sessão Baileys para este usuário."""
        return f"usuario_{self.user.id}"

    @staticmethod
    def _fernet():
        """Obtém o mecanismo de criptografia usando chave do ambiente."""
        key = getattr(settings, "WHATSAPP_TOKEN_ENCRYPTION_KEY", "")
        if not key:
            raise ValueError(
                "WHATSAPP_TOKEN_ENCRYPTION_KEY não está configurada no .env."
            )
        try:
            return Fernet(key.encode("utf-8"))
        except Exception as exc:
            raise ValueError(
                "WHATSAPP_TOKEN_ENCRYPTION_KEY é inválida."
            ) from exc

    def set_meta_access_token(self, token):
        """Criptografa e guarda o token de acesso da Meta."""
        token = (token or "").strip()
        if not token:
            return
        self.meta_access_token_encrypted = self._fernet().encrypt(
            token.encode("utf-8")
        ).decode("utf-8")

    def get_meta_access_token(self):
        """Descriptografa o token somente quando necessário para a API."""
        if not self.meta_access_token_encrypted:
            return ""
        try:
            return self._fernet().decrypt(
                self.meta_access_token_encrypted.encode("utf-8")
            ).decode("utf-8")
        except InvalidToken as exc:
            raise ValueError(
                "Não foi possível descriptografar o token da Meta. "
                "Verifique se a chave de criptografia original está configurada."
            ) from exc

    @property
    def has_meta_access_token(self):
        return bool(self.meta_access_token_encrypted)


class Mensagem(models.Model):
    """Registro de mensagens enviadas e recebidas."""

    DIRECAO_CHOICES = [
        ("recebida", "Recebida"),
        ("enviada", "Enviada"),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="mensagens")
    direcao = models.CharField("Direção", max_length=10, choices=DIRECAO_CHOICES)
    conteudo = models.TextField("Conteúdo")
    telefone_origem = models.CharField("Telefone Origem", max_length=20, blank=True)
    telefone_destino = models.CharField("Telefone Destino", max_length=20, blank=True)
    contato_nome = models.CharField("Nome do Contato", max_length=100, blank=True)
    tipo_resposta = models.CharField(
        "Tipo de Resposta",
        max_length=30,
        blank=True,
        help_text="palavra_chave, boas_vindas, fora_horario, manual",
    )
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Mensagem"
        verbose_name_plural = "Mensagens"
        ordering = ["-criado_em"]

    def __str__(self):
        return f"{self.get_direcao_display()} - {self.user.username} - {self.criado_em}"


class ContatoAtendido(models.Model):
    """Controle de contatos que já receberam boas-vindas."""

    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="contatos_atendidos"
    )
    telefone = models.CharField(max_length=20)
    primeira_mensagem_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Contato Atendido"
        verbose_name_plural = "Contatos Atendidos"
        unique_together = ("user", "telefone")

    def __str__(self):
        return f"{self.telefone} ({self.user.username})"
