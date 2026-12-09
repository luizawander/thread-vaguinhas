<div align="center">

# Thread de Vaguinhas · Pipeline ETL & Curadoria Tech

**Pipeline ETL incremental multi-fonte + plataforma web de curadoria e empacotamento de threads para divulgação de vagas Tech (Estágio, Trainee e Júnior — Brasil) no X/Twitter ([@HTMLUIZA](https://x.com/htmluiza)).**

![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-694671?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-OpenAPI%20Tipado-2b8a6d?style=flat-square&logo=fastapi&logoColor=white)
![Pydantic v2](https://img.shields.io/badge/Pydantic-v2-56375d?style=flat-square)
![SQLite WAL](https://img.shields.io/badge/SQLite-WAL%20Mode-38233e?style=flat-square&logo=sqlite&logoColor=white)
![Pytest](https://img.shields.io/badge/Tests-30%20Passing-2b8a6d?style=flat-square&logo=pytest&logoColor=white)
![Ruff](https://img.shields.io/badge/Lint-Ruff%20%2B%20CI-694671?style=flat-square)

<br />

![Pipeline ETL Animado — Thread de Vaguinhas](docs/assets/etl-pipeline.svg)

</div>

---

## O Problema & Visão de Engenharia

Divulgar vagas de entrada em tecnologia com recorrência semanal envolve desafios reais de **engenharia de dados** e **confiabilidade**:

- **Fontes heterogêneas e instáveis**: cada plataforma expõe dados de forma distinta (HTML público paginado com rate-limit agressivo no LinkedIn, GraphQL no Indeed, API REST multi-tenant no InHire).
- **Coleta incremental sem lacunas nem repetições**: uma busca não pode perder vagas publicadas na borda da janela anterior nem trazer de volta anúncios já revisados — inclusive quando a **mesma vaga** é publicada simultaneamente em dois sites diferentes.
- **Alto ruído em buscas abertas**: termos como *"Júnior"* ou *"Estágio"* retornam vagas administrativas, comerciais ou de senioridade incorreta quando não há um motor de classificação rigoroso.
- **Restrições reais de publicação no X/Twitter**: threads precisam agrupar 2 a 3 vagas por tweet respeitando o limite de **280 caracteres** com a regra oficial do encurtador `t.co` (qualquer URL equivale a **23 caracteres**).

Este projeto resolve esse fluxo ponta a ponta com arquitetura desacoplada, coleta **100% anônima** (sem credenciais ou cookies de contas pessoais), persistência transacional em **SQLite (WAL)**, API REST tipada em **FastAPI** e interface local de curadoria.

---

## Arquitetura do Pipeline ETL

```mermaid
flowchart LR
    subgraph E["1. Extract (Fontes Plugáveis via SourceRegistry)"]
        LI["LinkedIn Guest\n21 queries booleanas OR\nf_TPR + backoff/jitter 429"]
        IN["Indeed Brasil\nGraphQL via JobSpy\nhours_old + is_remote"]
        IH["InHire Multi-Tenant\n41+ empresas tech em paralelo\nThreadPoolExecutor + X-Tenant"]
    end

    subgraph T["2. Transform & Data Quality"]
        WM["Watermark Incremental\nlast_run.window_end → now\n(independente por fonte)"]
        CL["Classificador Tech & Nível\nEstágio · Trainee · Júnior\nBloqueia Sr/Pleno/Não-Tech"]
        EN["Enriquecimento\nModalidade · 27 UFs · Tech Tags"]
        FP["Deduplicação em 2 Camadas\n(source, external_id)\n+ SHA-256 cross-source"]
    end

    subgraph L["3. Load (SQLite WAL)"]
        DB[("data/vagas.db\n• jobs\n• scan_runs\n• inhire_tenants")]
    end

    subgraph S["4. Serve & Publish"]
        API["FastAPI Modular\nRouters · AppContainer DI\nOpenAPI Tipado (/docs)"]
        UI["Dashboard Web Local\nAbas por fonte · Filtros\nThread Packer (≤ 280 chars)"]
        CLI["CLI (run.py)\nwindow · scan · web"]
        CSV["ExportService\nStreaming CSV"]
    end

    LI --> WM
    IN --> WM
    IH --> WM
    WM --> CL --> EN --> FP --> DB
    DB --> API
    API --> UI
    API --> CSV
    DB --> CLI
```

### Comparativo das Fontes Implementadas

| Fonte | Estratégia de Extração | Concorrência / Rate Limit | Precisão Temporal | Cobertura |
| :--- | :--- | :--- | :--- | :--- |
| **LinkedIn** | Endpoint público `/jobs-guest/jobs/api` (HTML + detalhes sob demanda) | Pausa configurável + backoff exponencial com jitter para `HTTP 429` | Relativa (`há X horas`) / Data + `f_TPR` em segundos | 21 queries booleanas (`OR`) cobrindo Dev, Dados, IA/MLOps, QA, Cloud, Infra, Segurança, Mobile, UX/UI e Produto |
| **Indeed** | GraphQL público do Indeed Brasil via `python-jobspy` | Delay leve entre queries, sem Cloudflare HTML | `hours_old` dinâmico + `date_posted` | 17 queries Brasil (Estágio, Trainee e Júnior Tech) com `is_remote` e descrição completa |
| **InHire** | API REST oficial multi-tenant (`api.inhire.app`, header `X-Tenant`) | `ThreadPoolExecutor` (8 workers) com pré-filtro antes de buscar detalhes | **Exata até o segundo** (`lastPublishedAt` / `publishedAt` ISO UTC) | 41+ empresas tech brasileiras pré-cadastradas + gerenciamento dinâmico pela UI |

---

## Decisões Arquiteturais & Padrões Aplicados

1. **Registry Pattern + Instanciação Lazy** (`src/vagas/sources/registry.py`)
   - Todas as fontes são registradas via factories em `SourceRegistry`. O `JobScanner` instancia apenas as fontes solicitadas na execução e tanto o CLI (`run.py`) quanto a API/UI descobrem automaticamente novas fontes sem código hardcoded.
2. **Inversão de Dependência via `Protocol`** (`src/vagas/sources/protocols.py`)
   - O coletor do InHire depende apenas dos contratos `InHireTenantReader` e callback `on_tenant_resolved`, permanecendo desacoplado da implementação concreta de `JobStorage`.
3. **Separação Estrita entre Domínio, Serviços e Camada HTTP**
   - `BackgroundScanService` (`src/vagas/services/scan_runner.py`) e `ExportService` (`src/vagas/services/export_service.py`) encapsulam regras operacionais fora dos routers FastAPI, permitindo testes unitários diretos sem subir servidor HTTP.
   - `AppContainer` (`src/vagas/web/dependencies.py`) centraliza injeção de dependências via `app.state.container` e valida filtros de fonte contra o `SourceRegistry`.
4. **Watermark Incremental Independente por Fonte** (`src/vagas/schedule_window.py`)
   - Cada execução oficial grava `window_end` em `scan_runs` (`America/Sao_Paulo`). Na 1ª rodada de uma fonte, aplica lookback padrão de **72h**; nas seguintes, encadeia exatamente `last_run.window_end → now`. Modo de teste (`--test-run` / checkbox na UI) executa sem mover o ponteiro.
5. **Deduplicação em Duas Camadas + SQLite WAL** (`src/vagas/storage.py`, `src/vagas/text_utils.py`)
   - **Intra-fonte**: `UNIQUE(source, external_id)` + lookup leve via `list_external_ids_by_source()` (sem teto de paginação).
   - **Cross-source**: `content_fingerprint = SHA-256(empresa_normalizada | titulo_normalizado)[:16]` impede que a mesma vaga anunciada no Indeed e no InHire seja duplicada na curadoria.
   - **Concorrência**: SQLite configurado com `PRAGMA journal_mode=WAL` e `synchronous=NORMAL` para leitura simultânea da UI durante gravações em background, com migração idempotente de schema na inicialização.
6. **Thread Packer com Regra `t.co` do X/Twitter** (`src/vagas/tweet_formatter.py`)
   - Extrai automaticamente a UF entre os 27 estados brasileiros (incluindo mapeamento de capitais/regiões metropolitanas), omite o estado em vagas **Remotas**, remove ruído visual e empacota até **3 vagas por tweet** dentro do limite exato de **280 caracteres** (URL = 23 chars):
   ```text
   AMcom
   Pessoa Analista de Dados Júnior - Remoto
   https://amcom.inhire.app/vagas/...

   Vitru Educação
   Analista de Dados Junior - Presencial - PR
   https://vitru.inhire.app/vagas/...
   ```
7. **Testes Arquiteturais & CI Contínuo** (`tests/test_architecture.py`, `.github/workflows/ci.yml`)
   - Além de testes unitários de parsers, filtros, janela temporal, deduplicação e formatação, há uma suíte dedicada a validar **invariantes arquiteturais** (desacoplamento de protocolos, instanciação lazy, schemas OpenAPI tipados e validação consistente de fontes).

---

## Estrutura do Projeto

```text
vagas/
├── .github/workflows/ci.yml      # CI (Ruff + Pytest em Python 3.11, 3.12 e 3.13)
├── docs/assets/etl-pipeline.svg  # Diagrama animado do pipeline ETL
├── run.py                        # Entrypoint único (Web + CLI)
├── pyproject.toml                # Metadados, dependências, Pytest e Ruff
├── src/vagas/
│   ├── config.py                 # Queries booleanas, tenants InHire e AppConfig imutável
│   ├── models.py                 # Entidades de domínio (Job, RawJob, ScanRun, ScanWindow)
│   ├── text_utils.py             # Normalização Unicode, slugify e fingerprint SHA-256
│   ├── schedule_window.py        # Cálculo de watermark incremental e janela temporal
│   ├── filters.py                # Motor de classificação (nível, área tech, modalidade, tags)
│   ├── tweet_formatter.py        # Extração de UF, formatação limpa e Thread Packer (t.co)
│   ├── scanner.py                # Orquestrador ETL (Extract → Transform → Load)
│   ├── storage.py                # Persistência SQLite (WAL), migração e auditoria de runs
│   ├── services/
│   │   ├── scan_runner.py        # Execução assíncrona desacoplada da camada HTTP
│   │   └── export_service.py     # Geração de CSV em memória
│   ├── sources/
│   │   ├── base.py               # Contrato abstrato BaseJobSource
│   │   ├── protocols.py          # Protocols de inversão de dependência
│   │   ├── registry.py           # SourceRegistry + SourceContext (factories lazy)
│   │   ├── linkedin.py           # Coletor público anônimo do LinkedIn
│   │   ├── indeed.py             # Coletor GraphQL do Indeed Brasil
│   │   └── inhire.py             # Coletor paralelo multi-tenant do InHire
│   └── web/
│       ├── app.py                # Factory create_app + composição do AppContainer
│       ├── dependencies.py       # Injeção de dependências e validação de filtros
│       ├── schemas.py            # Contratos Pydantic v2 expostos no OpenAPI
│       ├── state.py              # Estado thread-safe da varredura em andamento
│       ├── routers/              # Endpoints modulados (jobs, scan, sources, inhire, system)
│       └── static/               # Interface local de curadoria (@HTMLUIZA)
└── tests/                        # 30 testes (unitários, integração e arquiteturais)
```

---

## Como Rodar Localmente

### 1. Instalar dependências (Windows PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Subir a interface web de curadoria

```powershell
python run.py
# Ou em outra porta (ex.: para não conflitar com containers Docker):
python run.py web --port 8085
```

- **Dashboard de curadoria:** `http://127.0.0.1:8000`
- **Documentação interativa da API (Swagger / OpenAPI):** `http://127.0.0.1:8000/docs`

### 3. Comandos via Terminal (CLI)

```powershell
# Inspecionar a próxima janela incremental de uma fonte
python run.py window --source linkedin
python run.py window --source indeed
python run.py window --source inhire

# Rodar varredura oficial (avança o watermark da fonte)
python run.py scan --source linkedin
python run.py scan --source indeed
python run.py scan --source inhire
python run.py scan --source all

# Rodar varredura de teste (últimas 24h, sem alterar o ponteiro oficial)
python run.py scan --source indeed --mode custom --hours 24 --pages 1 --test-run
```

---

## Como Adicionar uma Nova Fonte (ex.: Gupy, Greenhouse, Lever)

Graças ao `SourceRegistry`, adicionar uma nova plataforma requer apenas **3 passos**:

1. Criar `src/vagas/sources/<nova_fonte>.py` herdando de `BaseJobSource` (`name`, `display_name`, `badge_text`, `accent_color` e método `fetch()`).
2. Registrar a factory em `build_default_registry()` dentro de [`src/vagas/sources/registry.py`](src/vagas/sources/registry.py).
3. Rodar os testes — o **CLI (`run.py`)**, a **API REST (`/api/sources`, `/api/scan`)**, o **watermark independente** e a **nova aba na interface web** passam a funcionar automaticamente.

---

## Qualidade, Testes e CI

```powershell
# Executar toda a suíte de testes (unitários + integração + arquitetura)
.venv\Scripts\python.exe -m pytest -v

# Executar lint com Ruff
ruff check src tests run.py
```

> **Dica para demonstração visual no GitHub:** além do diagrama animado do ETL acima (`docs/assets/etl-pipeline.svg`), você pode gravar um clipe curto (15–20s) da interface rodando uma varredura ao vivo e montando uma thread e adicioná-lo como `docs/assets/demo.gif` ou vídeo `.mp4` logo abaixo do cabeçalho.
