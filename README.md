# ZapPro - SaaS de Autoresposta WhatsApp

Sistema multiusuário para pequenas empresas conectarem seu WhatsApp via QR Code e configurarem respostas automÃ¡ticas.

## Tecnologias

- **Backend:** Django 4.2 + SQLite
- **Frontend:** HTML, CSS, Bootstrap 5, JavaScript
- **WhatsApp:** Baileys (Node.js)
- **AutenticaÃ§Ã£o:** Django Authentication

## Estrutura do Projeto

```
ZapPro/
â”œâ”€â”€ accounts/          # Login, cadastro, perfil, senha
â”œâ”€â”€ dashboard/         # Dashboard principal
â”œâ”€â”€ whatsapp/          # ConexÃ£o WhatsApp e mensagens
â”œâ”€â”€ subscriptions/     # Planos e assinaturas
â”œâ”€â”€ autorespostas/     # Respostas automÃ¡ticas, boas-vindas, horÃ¡rio
â”œâ”€â”€ reports/           # RelatÃ³rios
â”œâ”€â”€ whatsapp-service/  # ServiÃ§o Node.js (Baileys)
â”œâ”€â”€ sessoes/           # SessÃµes WhatsApp por usuário
â”œâ”€â”€ templates/         # Templates HTML
â””â”€â”€ static/            # CSS e JS
```

## InstalaÃ§Ã£o

### 1. Backend Django

```bash
# Criar ambiente virtual (recomendado)
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # Linux

# Instalar dependÃªncias
pip install -r requirements.txt

# Criar .env e preencher DJANGO_SECRET_KEY/WHATSAPP_SERVICE_SECRET
copy .env.example .env       # Windows
# cp .env.example .env       # Linux
# Para gerar segredos: python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
# Para uso local, ajuste .env: DJANGO_DEBUG=True e
# DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1

# Migrar banco de dados
python manage.py migrate

# Criar planos e um administrador próprio
python manage.py setup_planos
python manage.py createsuperuser

# Iniciar servidor
python manage.py runserver
```

### 2. ServiÃ§o WhatsApp (Node.js)

```bash
cd whatsapp-service
npm install
# Configure API_SECRET no ambiente, igual a WHATSAPP_SERVICE_SECRET do .env
npm start
```

> **Requisito:** Node.js 18+ instalado no sistema.

### 3. Acessar o sistema

- **URL:** http://localhost:8000
- **Admin:** Crie seu usuário administrador com `python manage.py createsuperuser`.

## Planos

| Plano    | WhatsApp | Respostas    | Horário | Preço      |
|----------|----------|--------------|---------|------------|
| Gratuito | 1        | Até 10       | Não     | R$ 0       |
| Básico   | 1        | Ilimitadas   | Sim     | R$ 29,90   |
| Premium  | 3        | Ilimitadas   | Sim     | R$ 59,90   |

## Funcionalidades

- Login, cadastro, recuperaÃ§Ã£o de senha, perfil
- Dashboard com mÃ©tricas em tempo real
- ConexÃ£o WhatsApp via QR Code (sessÃ£o isolada por usuário)
- CRUD de respostas automÃ¡ticas por palavra-chave
- Mensagem de boas-vindas configurÃ¡vel
- Horário de atendimento com mensagem automÃ¡tica
- Gerenciamento manual de assinaturas (admin)
- RelatÃ³rios de mensagens e usuários
- Middleware de verificaÃ§Ã£o de assinatura ativa

## SessÃµes WhatsApp

Cada usuário possui sessÃ£o isolada:

```
sessoes/
â”œâ”€â”€ usuario_1/
â”œâ”€â”€ usuario_2/
â””â”€â”€ usuario_3/
```

## Deploy em VPS Linux

Siga a seção **Configuração segura para VPS** abaixo. Não exponha o Gunicorn
diretamente à Internet nem publique a porta 3001 do serviço WhatsApp.

## Futuras IntegraÃ§Ãµes

O cÃ³digo estÃ¡ preparado para:

- **Mercado Pago** â€” campos comentados em `subscriptions/models.py`
- **WhatsApp API Oficial** â€” campos comentados em `whatsapp/models.py`

## SeguranÃ§a

- CSRF protection em todos os formulÃ¡rios
- Cada usuário acessa apenas seus prÃ³prios dados
- Middleware de verificaÃ§Ã£o de assinatura
- API Secret entre Django e serviÃ§o Baileys
- SessÃµes WhatsApp isoladas por usuário

## Configuração segura para VPS

Configure `.env` com valores aleatórios e únicos para `DJANGO_SECRET_KEY`
(50 ou mais caracteres), `WHATSAPP_SERVICE_SECRET` e `CAKTO_WEBHOOK_SECRET`
(pelo menos 32 caracteres). Gere `WHATSAPP_TOKEN_ENCRYPTION_KEY` com
`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
e mantenha backup seguro: trocar/perder essa chave impede descriptografar
tokens Meta armazenados. Use o mesmo valor de `WHATSAPP_SERVICE_SECRET`
como `API_SECRET` no ambiente do processo Node/PM2. Defina também
`DJANGO_ALLOWED_HOSTS`, origens HTTPS em `DJANGO_CSRF_TRUSTED_ORIGINS` e SMTP
para recuperação de senha.

```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
python -c "import secrets; print(secrets.token_hex(32))"
pip install -r requirements.txt
python manage.py check --deploy
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py setup_planos
python manage.py createsuperuser
gunicorn zappro.wsgi:application --bind 127.0.0.1:8000
cd whatsapp-service
pm2 start ecosystem.config.cjs
```

Use Nginx com TLS à frente do Gunicorn e mantenha a porta 3001 acessível
somente localmente. Permita externamente apenas SSH/HTTP/HTTPS, configure o
proxy para `X-Forwarded-Proto https` e confie nele somente se for controlado
por você. Ative HSTS para subdomínios apenas se todos usarem HTTPS; preload
deve ser uma escolha explícita. Proteja backups do SQLite, `media/` e
`sessoes/` fora do repositório.

## LicenÃ§a

Projeto privado - ZapPro Â© 2026
