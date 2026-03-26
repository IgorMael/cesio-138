# Cesio-138

Download de vídeos do Globoplay — incluindo conteúdo protegido por Widevine DRM — com interface gráfica baseada em Electron.

> **Uso pessoal.** Respeite os Termos de Uso do Globoplay e a legislação de direitos autorais.

---

## Funcionalidades

- **Browser embutido** — Acesse o Globoplay normalmente dentro do app e faça login com sua conta (suporte a captcha ArkoseLabs)
- **Captura automática de sessão** — O cookie `GLBID` é extraído automaticamente, sem precisar abrir DevTools
- **Widevine DRM** — Extrai a chave de conteúdo via sua CDM local e descriptografa com shaka-packager
- **Fila de downloads** — Múltiplos downloads simultâneos com progresso em tempo real
- **Metadados ricos** — Nome do programa, temporada, episódio, duração — extraídos do DOM da página
- **Nomes inteligentes** — Arquivos salvos como `Show - S01E05 - Título do Episódio.mp4`
- **Cache de chaves** — Evita requisições repetidas ao servidor de licença
- **Modo CLI** — Pode ser usado sem interface gráfica via terminal
- **Arquitetura extensível** — Novos provedores podem ser adicionados sem alterar o pipeline de download

---

## Tecnologias

| Camada | Tecnologia |
|---|---|
| Frontend | Electron 33, React 18, TypeScript 5, Vite 6, Tailwind CSS 3 |
| Backend | Python 3.11, httpx, pywidevine 1.8, lxml, protobuf |
| IPC | Protocolo JSONL via stdin/stdout (Electron ↔ processo Python filho) |
| DRM | pywidevine (CDM), shaka-packager (descriptografia) |
| Download | N_m3u8DL-RE (DASH/HLS + mux) |
| Muxing | ffmpeg / ffprobe |
| Empacotamento | PyInstaller (backend) + electron-builder (app) |

---

## Pré-requisitos

- Node.js ≥ 18 e npm
- Python 3.8+
- Um arquivo `device.wvd` (Widevine CDM — veja `docs/CDM_EXTRACTION.md`)
- Conta ativa no Globoplay com assinatura

---

## Instalação e desenvolvimento

```bash
# 1. Clone o repositório
git clone https://github.com/SEU_USER/cesio-138.git
cd cesio-138

# 2. Setup inicial (instala dependências do sistema, cria venv, npm install)
bash setup.sh

# 3. Coloque seu device.wvd na raiz do projeto
cp /caminho/para/device.wvd .

# 4. Rode em modo desenvolvimento (Electron + hot-reload)
cd frontend && npm run electron:dev
```

### Modo CLI (sem interface gráfica)

```bash
source venv/bin/activate

# com variáveis de ambiente
GLOBO_EMAIL=seu@email.com GLOBO_PASSWORD=suasenha python -m backend.main "https://globoplay.globo.com/v/12345678"

# ou com token direto
GLOBO_TOKEN=seu_glbid python -m backend.main "https://globoplay.globo.com/v/12345678"
```

---

## Build para distribuição

### Build local (plataforma atual)

```bash
# Gera AppImage (Linux) ou instalador .exe (Windows com Git Bash/MSYS2)
./build-dist.sh

# Pular o download dos binários externos (se já estiverem em app-data/bin/)
./build-dist.sh --skip-bins
```

O script faz automaticamente:
1. Congela o backend Python com **PyInstaller** → `app-data/bin/cesio-backend`
2. Baixa os binários externos (N_m3u8DL-RE, shaka-packager, ffmpeg)
3. Compila o frontend e empacota com `electron-builder`

Os artefatos ficam em `release/`.

### Build automático para Linux + Windows (GitHub Actions)

Crie uma tag de versão para disparar o build nas duas plataformas em paralelo:

```bash
git tag v1.0.0
git push origin main --tags
```

O workflow roda nativamente em `ubuntu-22.04` e `windows-latest`, produzindo:
- Linux: `.AppImage` e `.tar.gz`
- Windows: instalador NSIS `.exe` e versão portable

Os artefatos são publicados automaticamente como um **Draft Release** no GitHub.

Você também pode disparar manualmente em **Actions → Build & Release → Run workflow**.

---

## Estrutura do projeto

```
cesio-138/
├── backend/                  # Pipeline Python
│   ├── main.py               # Entry point (CLI + modo IPC)
│   ├── config.py             # Configuração global e resolução de binários
│   ├── cache.py              # Cache KID:KEY em .keycache/keys.json
│   ├── downloader.py         # Orquestração do download completo
│   ├── drm/
│   │   ├── pssh.py           # Extração de PSSH do manifesto MPD
│   │   └── widevine.py       # Obtenção da chave de conteúdo Widevine
│   └── providers/
│       ├── base.py           # Interfaces abstratas BaseAuth / BaseVideo
│       └── globoplay.py      # Autenticação e sessão de vídeo do Globoplay
├── frontend/                 # Interface Electron + React
│   ├── electron/
│   │   ├── main.ts           # Processo principal do Electron
│   │   ├── preload.cts       # Context bridge (exposição de IPC)
│   │   └── python-bridge.ts  # Gerenciador do processo Python filho
│   ├── src/
│   │   ├── App.tsx           # Shell, layout e estado global
│   │   ├── components/       # TitleBar, Sidebar, BrowserPanel, DownloadPanel, SettingsPanel
│   │   └── hooks/            # usePython, useDownloads, useCookies
│   ├── electron-builder.yml  # Configuração de empacotamento
│   └── package.json
├── docs/
│   ├── CDM_EXTRACTION.md     # Como extrair o device.wvd de um Android
│   ├── PROJECT.md            # Arquitetura e decisões de design
│   ├── EXTENDING.md          # Como adicionar novos provedores
│   └── REFERENCE.md          # Referência de IPC e configurações
├── .github/workflows/
│   └── build.yml             # CI multi-plataforma (Linux + Windows)
├── build-dist.sh             # Script de build local
├── setup.sh                  # Setup do ambiente de desenvolvimento
└── requirements.txt          # Dependências Python (para PyInstaller/CI)
```

---

## Variáveis de ambiente (CLI)

| Variável | Descrição |
|---|---|
| `GLOBO_EMAIL` | E-mail da conta Globoplay |
| `GLOBO_PASSWORD` | Senha da conta Globoplay |
| `GLOBO_TOKEN` | Cookie `GLBID` diretamente (alternativa ao login) |

Na interface gráfica, a autenticação é feita pelo browser embutido — essas variáveis não são necessárias.

---

## Como obter o `device.wvd`

O arquivo `device.wvd` contém as chaves privadas de uma CDM Widevine extraída de um dispositivo Android. Veja o guia completo em [`docs/CDM_EXTRACTION.md`](docs/CDM_EXTRACTION.md).

> O `device.wvd` **nunca** é incluído no repositório (está no `.gitignore`).

---

## Adicionando novos provedores

Veja [`docs/EXTENDING.md`](docs/EXTENDING.md) para um guia passo a passo de como implementar suporte a outros serviços de streaming.
