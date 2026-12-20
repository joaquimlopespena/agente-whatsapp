# Agente WhatsApp - Barbearia Navalha

Assistente virtual para atendimento da Barbearia Navalha pelo WhatsApp. O projeto recebe mensagens via webhook, mantém o histórico por contato, processa texto, áudio e imagem e envia respostas curtas pelo WhatsApp usando uma integração com o WAHA.

A identidade, o tom e as regras de atendimento da assistente "Duda" são definidos no arquivo [prompts/system_prompt.md](prompts/system_prompt.md).

## Funcionalidades

- Atendimento em linguagem natural com Pydantic AI e OpenAI.
- Histórico separado por contato, persistido em arquivos JSON.
- Agrupamento de mensagens recebidas em um intervalo configurável.
- Trânsito de estados no WhatsApp, como "lida", "digitando" e "parou de digitar".
- Transcrição de áudio em português.
- Descrição de imagens enviadas pelos clientes.
- Processamento das mídias antes de enviá-las ao agente.
- Interface de terminal para testar conversas sem WhatsApp.
- Execução em Docker Compose com WAHA e o agente em serviços separados.

## Como funciona

1. O WAHA envia o evento `message.any` para `POST /webhook`.
2. A API distingue mensagens do cliente, da equipe pelo celular e da Duda pela API.
3. Textos são enviados diretamente para o lote de mensagens do contato.
4. Áudios são baixados do WAHA e transcritos pela API de áudio da OpenAI.
5. Imagens são baixadas, validadas e descritas pela API da OpenAI.
6. Mensagens enviadas em sequência são agrupadas por uma janela configurada por `BUFFER_SEGUNDOS`.
7. O agente gera uma resposta usando o prompt do sistema e o histórico daquele contato.
8. A resposta é dividida em até três mensagens curtas e enviada pelo WAHA.
9. O histórico serializado da conversa é atualizado na pasta `historico/`.

> O agente ainda não possui acesso à agenda. Solicitações de agendamento são registradas na conversa e a equipe deve confirmar manualmente.

## Arquitetura

```mermaid
flowchart LR
    C[Cliente WhatsApp] --> W[WAHA]
    W -->|Webhook POST /webhook| A[FastAPI]

    subgraph Agente Python
        A --> R[Ritmo e lote de mensagens]
        R --> AG[Agente Pydantic AI]
        AG --> H[Histórico JSON]
        R --> M[Processamento de mídia]
        M -->|Transcrição ou descrição| O[OpenAI API]
        AG -->|Resposta| R
        R --> WA[Cliente WAHA]
    end

    WA -->|sendSeen / sendText| W
    W --> C
```

### Componentes

| Arquivo ou diretório | Responsabilidade |
| --- | --- |
| [app/main.py](app/main.py) | Recebe os webhooks, valida eventos e cria lotes de texto ou mídia. |
| [app/ritmo.py](app/ritmo.py) | Agrupa mensagens, controla "digitando", divide respostas e mantém a ordem por contato. |
| [app/agent.py](app/agent.py) | Configura o agente Pydantic AI, o prompt e a data atual de São Paulo. |
| [app/memory.py](app/memory.py) | Lê e salva o histórico das últimas mensagens em `historico/<contato>.json`. |
| [app/midia.py](app/midia.py) | Baixa, valida, transcreve áudio e descreve imagem pela OpenAI. |
| [app/whatsapp.py](app/whatsapp.py) | Comunica-se com as APIs `sendSeen`, `startTyping`, `stopTyping` e `sendText` do WAHA. |
| [app/config.py](app/config.py) | Carrega as configurações por variáveis de ambiente. |
| [prompts/system_prompt.md](prompts/system_prompt.md) | Define a identidade, o tom e as regras da assistente. |
| [chat.py](chat.py) | Cliente local de terminal para testes sem o WhatsApp. |
| [docker-compose.yml](docker-compose.yml) | Inicializa o agente e o WAHA. |
| [docker-compose.vps.yml](docker-compose.vps.yml) | Herda a configuração principal e envia o webhook pela rede interna do Compose na VPS. |
| [docker-compose.override.yml](docker-compose.override.yml) | Ajusta a porta do painel WAHA e mantém o gerenciamento local em `127.0.0.1`. |

## Pré-requisitos

- Docker Desktop com Docker Compose.
- Conta na OpenAI e uma chave de API.
- Windows, Linux ou macOS.
- WhatsApp disponível para parear na instância do WAHA.

Opcional para executar fora do Docker:

- Python 3.14 ou mais recente.
- `pip` e ambiente virtual.

## Configuração

Copie o arquivo de exemplo:

```powershell
Copy-Item .env.example .env
```

No Linux ou macOS:

```bash
cp .env.example .env
```

Preencha o arquivo `.env`:

| Variável | Obrigatória | Descrição |
| --- | --- | --- |
| `OPENAI_API_KEY` | Sim | Chave usada pelo agente e pelo processamento de mídia. |
| `MODELO_MIDIA` | Não | Modelo usado para descrição de imagens. Padrão: `gpt-6-luna`. |
| `WAHA_URL` | No Docker, configurada automaticamente | URL da API WAHA. Fora do Docker: `http://localhost:3000`. |
| `WAHA_API_KEY` | Sim | Chave compartilhada pelo serviço agente e pelo WAHA. |
| `WAHA_DASHBOARD_USERNAME` | Não | Usuário do painel do WAHA. |
| `WAHA_DASHBOARD_PASSWORD` | Não | Senha do painel do WAHA. |
| `BUFFER_SEGUNDOS` | Não | Tempo de espera para agrupar mensagens. Padrão: `2`. |
| `PAUSA_MINUTOS` | Não | Minutos desde a última mensagem da equipe ou o início da pausa. Padrão: `120`. |

Não envie `.env` ou o conteúdo das chaves para o repositório.

## Executando com Docker

Construa e inicie os serviços:

```powershell
docker compose up -d --build
```

Ou use o atalho disponível no Makefile:

```powershell
make up
```

Os serviços ficam disponíveis em:

- Agente: `http://127.0.0.1:8000`
- Painel WAHA: `http://127.0.0.1:3000`

O webhook configurado pelo Compose aponta para:

```text
http://host.docker.internal:8000/webhook
```

No painel do WAHA:

1. Inicie uma sessão do WhatsApp.
2. Escaneie o QR Code.
3. Confirme que os eventos de mensagem estão enviados para o webhook.
4. Envie uma mensagem para validar o fluxo completo.

Para acompanhar os logs:

```powershell
docker compose logs -f agente
docker compose logs -f waha
```

Para parar:

```powershell
docker compose down
```

O volume `waha_sessions` preserva o vínculo da sessão do WhatsApp. Os arquivos de conversa em `historico/` são montados como volume no contêiner do agente.

## Desenvolvimento com hot reload

O Compose Watch sincroniza alterações sem reconstruir dependências:

```powershell
docker compose watch --prune=false
```

O atalho equivalente é:

```powershell
make watch
```

Alterações em `app/`, `prompts/` e `chat.py` são sincronizadas. Mudanças em `requirements.txt` ou no `Dockerfile` acionam reconstrução da imagem.

## Executando localmente

Inicie o WAHA separadamente ou mantenha-o no Docker e execute o agente localmente.

```powershell
py -3.14 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

No Linux ou macOS, use:

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### Testar pelo terminal

```powershell
python chat.py
```

O contato padrão é `joaquim`. Dentro do chat:

- Digite uma mensagem para conversar.
- Use `/contato nome` para trocar o histórico.
- Digite `sair` para encerrar.

## Estrutura do projeto

```text
agente-whatsapp/
├── app/
│   ├── agent.py      # configuração do agente Pydantic AI
│   ├── config.py     # variáveis de ambiente
│   ├── main.py       # webhook FastAPI
│   ├── memory.py     # persistência do histórico
│   ├── midia.py      # download, áudio e imagem
│   ├── ritmo.py      # lotes, fila e envio das respostas
│   └── whatsapp.py   # chamadas HTTP para o WAHA
├── historico/        # histórico JSON por contato
├── prompts/
│   └── system_prompt.md
├── chat.py           # teste de conversa no terminal
├── Dockerfile
├── Makefile
├── docker-compose.yml
├── docker-compose.override.yml
├── requirements.txt
├── .env.example
└── README.md
```

## Regras de processamento

### Texto

Mensagens textuais são agrupadas pelo contato e pela sessão. O temporizador é reiniciado quando chega outra mensagem dentro da janela.

### Áudio

São aceitos formatos compatíveis como OGG/Opus, MP3, MP4/M4A, WAV, WEBM e FLAC. O arquivo é limitado a 25 MB e enviado para a transcrição em português.

### Imagem

São aceitas imagens JPEG, PNG, WEBP e GIF não animadas, com até 25 megapixels e 25 MB. GIFs animados são ignorados. Legendas são preservadas e anexadas à descrição.

### Histórico

Cada contato tem até 20 mensagens em `historico/`. Quando a equipe escreve pelo celular, a Duda pausa e registra a mensagem com a marca `[atendente humano]`. As mensagens do cliente continuam no histórico durante a pausa.

Um 👍 sozinho, com qualquer tom de pele, encerra a pausa sem entrar no histórico. A Duda só responde na próxima mensagem do cliente. Se a equipe não enviar o joinha, a primeira mensagem do cliente após `PAUSA_MINUTOS` retoma o atendimento. No terminal, use `/equipe <texto>` e `/equipe 👍` para simular essas ações.

## Endpoint

### `POST /webhook`

Corpo esperado do WAHA:

```json
{
  "event": "message.any",
  "session": "default",
  "payload": {
    "from": "5511999999999@c.us",
    "fromMe": false,
    "body": "Olá",
    "hasMedia": false,
    "id": "mensagem-id"
  }
}
```

A resposta padrão é:

```json
{
  "ok": true
}
```

Grupos, status e listas de transmissão são ignorados. Para mensagens com `fromMe: true`, o contato vem de `to`. Só entram no histórico as enviadas pelo celular (`source: app`). As da Duda (`source: api`) já estão registradas.

## Personalização

Edite [prompts/system_prompt.md](prompts/system_prompt.md) para alterar:

- nome e personalidade da assistente;
- serviços e preços;
- horário e endereço;
- regras de agendamento;
- limites e mensagens permitidas;
- formato das respostas.

Reinicie o processo após a alteração. Com Docker Compose Watch, o prompt é sincronizado e o serviço é reiniciado automaticamente.

## Limitações conhecidas

- Não há integração real com uma agenda.
- Não há confirmação automática de horários ou pagamentos.
- O histórico é armazenado localmente em JSON, não em banco de dados.
- Não há autenticação no endpoint `/webhook`.
- O projeto mantém uma trava por contato, mas não utiliza uma fila distribuída.
- O formato do webhook depende da versão e da configuração do WAHA.

Para uma implantação pública, coloque o webhook atrás de HTTPS e faça o controle de origem, autenticação e proteção contra reenvios.

## Solução de problemas

### O webhook não recebe mensagens

- Confirme que o WAHA está ativo em `127.0.0.1:3000`.
- Confirme `WHATSAPP_HOOK_URL` e `WHATSAPP_HOOK_EVENTS=message.any`. Assine apenas esse evento para evitar duplicatas.
- Confirme que a sessão do WhatsApp está conectada.
- Verifique os logs de ambos os contêineres.

### O agente não responde

- Confirme `OPENAI_API_KEY`.
- Confirme `WAHA_URL` e `WAHA_API_KEY`.
- Verifique se a chamada à API da OpenAI está concluindo sem erros.
- Consulte `docker compose logs -f agente`.

### Áudio ou imagem não é processado

- Confirme que a URL publicada pelo WAHA pode ser convertida em uma rota `/api/files/...`.
- Confirme limites de tamanho e formato.
- Verifique a chave da OpenAI e o modelo configurado em `MODELO_MIDIA`.

### Painel ou porta já está em uso

Altere as publicações de portas em [docker-compose.yml](docker-compose.yml) ou [docker-compose.override.yml](docker-compose.override.yml). Os serviços continuam se comunicando pela rede interna do Compose.
