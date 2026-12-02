from django import forms
from django.contrib import admin

from .models import ContatoAtendido, Mensagem, WhatsAppConnection


class WhatsAppConnectionForm(forms.ModelForm):
    meta_access_token = forms.CharField(
        label="Novo token de acesso da Meta",
        required=False,
        widget=forms.PasswordInput(
            render_value=False,
            attrs={"autocomplete": "new-password"},
        ),
        help_text=(
            "Cole o token da Meta. Ele será criptografado ao salvar. "
            "Deixe vazio para manter o token atual."
        ),
    )

    class Meta:
        model = WhatsAppConnection
        fields = "__all__"


@admin.register(WhatsAppConnection)
class WhatsAppConnectionAdmin(admin.ModelAdmin):
    form = WhatsAppConnectionForm

    list_display = (
        "user",
        "provider",
        "status",
        "numero_telefone",
        "meta_phone_number_id",
        "atualizado_em",
    )
    list_filter = ("provider", "status")
    search_fields = ("user__username", "numero_telefone", "meta_phone_number_id")

    fieldsets = (
        (
            "Conexão",
            {
                "fields": (
                    "user",
                    "provider",
                    "status",
                    "numero_telefone",
                    "nome_perfil",
                    "qr_code",
                    "conectado_em",
                )
            },
        ),
        (
            "WhatsApp Cloud API — Meta",
            {
                "fields": (
                    "meta_phone_number_id",
                    "meta_waba_id",
                    "meta_display_phone_number",
                    "meta_connected_at",
                    "meta_access_token",
                    "has_meta_access_token",
                ),
                "description": (
                    "Preencha os identificadores e o token fornecidos "
                    "pela Meta para conectar este cliente."
                ),
            },
        ),
        (
            "Controle",
            {"fields": ("atualizado_em",)},
        ),
    )

    readonly_fields = ("has_meta_access_token", "atualizado_em")

    def save_model(self, request, obj, form, change):
        token = form.cleaned_data.get("meta_access_token")
        if token:
            obj.set_meta_access_token(token)
        super().save_model(request, obj, form, change)


@admin.register(Mensagem)
class MensagemAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "direcao",
        "conteudo",
        "telefone_origem",
        "tipo_resposta",
        "criado_em",
    )
    list_filter = ("direcao", "tipo_resposta")
    search_fields = ("conteudo", "user__username")
    date_hierarchy = "criado_em"


@admin.register(ContatoAtendido)
class ContatoAtendidoAdmin(admin.ModelAdmin):
    list_display = ("user", "telefone", "primeira_mensagem_em")
    search_fields = ("telefone", "user__username")
