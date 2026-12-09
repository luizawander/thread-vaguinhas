<div align="center">

# Thread de Vaguinhas · Pipeline ETL Medallion & Curadoria Tech

**Pipeline ETL incremental multi-fonte em Arquitetura Medallion (`Bronze → Silver → Gold`) + plataforma web de curadoria e empacotamento de threads para divulgação de vagas Tech (Estágio, Trainee e Júnior — Brasil) no X/Twitter ([@HTMLUIZA](https://x.com/htmluiza)).**

![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-694671?style=flat-square&logo=python&logoColor=white)
![Architecture Medallion](https://img.shields.io/badge/Architecture-Medallion%20(Bronze%20%C2%B7%20Silver%20%C2%B7%20Gold)-b46d22?style=flat-square)
![FastAPI](https://img.shields.io/badge/FastAPI-OpenAPI%20Tipado-2b8a6d?style=flat-square&logo=fastapi&logoColor=white)
![SQLite WAL](https://img.shields.io/badge/SQLite-WAL%20Mode-38233e?style=flat-square&logo=sqlite&logoColor=white)
![Pytest](https://img.shields.io/badge/Tests-32%20Passing-2b8a6d?style=flat-square&logo=pytest&logoColor=white)
![Ruff](https://img.shields.io/badge/Lint-Ruff%20%2B%20CI-694671?style=flat-square)

<br />

![Arquitetura Medallion Animada — Thread de Vaguinhas](docs/assets/etl-pipeline.svg)

</div>

---

## O Problema & Visão de Engenharia de Dados

Divulgar vagas de entrada em tecnologia com recorrência semanal envolve desafios reais de **engenharia de dados** e **confiabilidade**:

- **Fontes heterogêneas e instáveis**: cada plataforma expõe dados de forma distinta (HTML público paginado com rate-limit agressivo no LinkedIn, GraphQL no Indeed, API REST multi-tenant no InHire).
- **Rastreabilidade e reprocessamento sem refazer scraping**: se uma regra de classificação de vagas evoluir, não faz sentido gastar requisições externas novamente — os dados brutos precisam ser preservados para **replay offline**.
- **Coleta incremental sem lacunas nem duplicatas cross-source**: uma busca não pode perder vagas publicadas na borda da janela anterior nem duplicar anúncios publicados simultaneamente em dois sites diferentes.
- **Restrições reais de publicação no X/Twitter**: threads agrupam 2 a 3 vagas por tweet respeitando o limite de **280 caracteres** com a regra oficial do encurtador `t.co` (qualquer URL equivale a **23 caracteres**).

Este projeto resolve o ciclo completo com **Arquitetura Medallion (`Bronze → Silver → Gold`)**, coleta **100% anônima**, persistência transacional em **SQLite (WAL)**, API REST tipada em **FastAPI** e dashboard web local.

---

## Arquitetura Medallion (`Bronze → Silver → Gold`)

```mermaid
flowchart LR
    subgraph EXT["Extract (Fontes Plugáveis via SourceRegistry)"]
        LI["LinkedIn Guest\n21 queries booleanas OR\nf_TPR + backoff/jitter 429"]
        IN["Indeed Brasil\nGraphQL via JobSpy\nhours_old + is_remote"]
        IH["InHire Multi-Tenant\n41+ empresas tech em paralelo\nThreadPoolExecutor + X-Tenant"]
    end

    subgraph BRZ["Camada BRONZE (Raw · Append-Only · Lineage)"]
        B_TBL[("bronze_raw_jobs\n• raw_payload (JSON bruto)\n• scan_run_id (FK)\n• processing_status\n• ingested_at")]
    end

    subgraph SLV["Camada SILVER (Cleansed · Conformed · Deduplicated)"]
        S_TBL[("jobs + VIEW silver_jobs\n• bronze_job_id (FK → Bronze)\n• UNIQUE(source, external_id)\n• SHA-256 cross-source fp\n• level · work_mode · state_uf · tech_tags")]
    end

    subgraph GLD["Camada GOLD (Data Marts & Serving Views)"]
        G1[("gold_etl_quality_funnel\nyield % e descartes por motivo")]
        G2[("gold_market_metrics\nUF · remoto · nível · fonte")]
        G3[("gold_thread_ready_jobs\nThread Packer X (≤ 280 chars)")]
    end

    LI --> B_TBL
    IN --> B_TBL
    IH --> B_TBL
    B_TBL -->|"Transform + Filtro Tech + Watermark"| S_TBL
    B_TBL -.->|"Reprocessamento Offline (sem HTTP)"| S_TBL
    S_TBL --> G2
    S_TBL --> G3
    B_TBL --> G1
```

### Responsabilidade de Cada Camada no SQLite (`data/vagas.db`)

| Camada | Objeto no Banco | Papel no Pipeline | Benefício Prático |
| :--- | :--- | :--- | :--- |
| **Controle** | `scan_runs` | Watermarks (`window_start`, `window_end`), fontes executadas e totais por rodada | Garante coleta incremental exata e independente por fonte |
| **Bronze** | `bronze_raw_jobs` | Tabela **append-only** com o `raw_payload` JSON completo de **100%** das vagas ingeridas + `processing_status` (`accepted`, `duplicate_id`, `duplicate_cross_source`, `wrong_level`, `non_tech`, `out_of_window`) | Auditoria completa e **reprocessamento offline** (`run.py reprocess` / `POST /api/medallion/reprocess`) sem novas chamadas externas |
| **Silver** | `jobs` + `VIEW silver_jobs` | Registros limpos, tipados, normalizados (`state_uf`, `work_mode`, `level`, `tech_tags`), deduplicados em 2 camadas e ligados à origem via `bronze_job_id` | Fonte confiável de verdade com linhagem ponta a ponta (`Silver → Bronze → scan_runs`) |
| **Gold** | `VIEW gold_thread_ready_jobs`<br>`VIEW gold_market_metrics`<br>`VIEW gold_etl_quality_funnel` | Views SQL prontas para consumo de produto e analytics (fila da thread, distribuição do mercado tech por UF/remoto/nível e taxa de aproveitamento do ETL por fonte) | Servidas diretamente pela API (`GET /api/medallion/summary`), CLI (`run.py medallion`), CSV e Dashboard |

---

## Comparativo das Fontes Implementadas

| Fonte | Estratégia de Extração | Concorrência / Rate Limit | Precisão Temporal | Cobertura |
| :--- | :--- | :--- | :--- | :--- |
| **LinkedIn** | Endpoint público `/jobs-guest/jobs/api` (HTML + detalhes sob demanda) | Pausa configurável + backoff exponencial com jitter para `HTTP 429` | Relativa (`há X horas`) / Data + `f_TPR` em segundos | 21 queries booleanas (`OR`) cobrindo Dev, Dados, IA/MLOps, QA, Cloud, Infra, Segurança, Mobile, UX/UI e Produto |
| **Indeed** | GraphQL público do Indeed Brasil via `python-jobspy` | Delay leve entre queries, sem Cloudflare HTML | `hours_old` dinâmico + `date_posted` | 17 queries Brasil (Estágio, Trainee e Júnior Tech) com `is_remote` e descrição completa |
| **InHire** | API REST oficial multi-tenant (`api.inhire.app`, header `X-Tenant`) | `ThreadPoolExecutor` (8 workers) com pré-filtro antes de buscar detalhes | **Exata até o segundo** (`lastPublishedAt` / `publishedAt` ISO UTC) | 41+ empresas tech brasileiras pré-cadastradas + gerenciamento dinâmico pela UI |

---

## Decisões Arquiteturais & Padrões Aplicados

1. **Registry Pattern + Instanciação Lazy** (`src/vagas/sources/registry.py`)
   - Fontes registradas via factories em `SourceRegistry`. O `JobScanner` instancia apenas as fontes selecionadas e CLI, API e abas da UI se atualizam automaticamente.
2. **Inversão de Dependência via `Protocol`** (`src/vagas/sources/protocols.py`)
   - O coletor do InHire depende apenas do protocolo `InHireTenantReader` e de um callback, sem acoplamento direto a `JobStorage`.
3. **Separação Estrita entre Domínio, Serviços e Camada HTTP**
   - `BackgroundScanService` (`src/vagas/services/scan_runner.py`) e `ExportService` (`src/vagas/services/export_service.py`) encapsulam regras operacionais fora dos routers FastAPI.
   - `AppContainer` (`src/vagas/web/dependencies.py`) centraliza injeção de dependências via `app.state.container` e valida filtros de fonte contra o `SourceRegistry`.
4. **Deduplicação em Duas Camadas + SQLite WAL** (`src/vagas/storage.py`, `src/vagas/text_utils.py`)
   - **Intra-fonte**: `UNIQUE(source, external_id)` + lookup leve via `list_external_ids_by_source()`.
   - **Cross-source**: `content_fingerprint = SHA-256(empresa_normalizada | titulo_normalizado)[:16]` impede duplicatas entre fontes diferentes.
   - **Concorrência**: `PRAGMA journal_mode=WAL` + migração idempotente de schema na inicialização.
5. **Thread Packer com Regra `t.co` do X/Twitter** (`src/vagas/tweet_formatter.py`)
   - Extrai automaticamente a UF entre os 27 estados brasileiros (incluindo mapeamento de capitais/regiões metropolitanas), omite o estado em vagas **Remotas** e empacota até **3 vagas por tweet** dentro do limite exato de **280 caracteres** (`URL = 23 chars`):
   ```text
   AMcom
   Pessoa Analista de Dados Júnior - Remoto
   https://amcom.inhire.app/vagas/...

   Vitru Educação
   Analista de Dados Junior - Presencial - PR
   https://vitru.inhire.app/vagas/...
   ```
6. **Testes Arquiteturais, Medallion & CI Contínuo** (`tests/test_architecture.py`, `tests/test_medallion.py`, `.github/workflows/ci.yml`)
   - `32` testes cobrindo invariantes arquiteturais, linhagem Bronze → Silver → Gold, reprocessamento offline, deduplicação cross-source, parsers, filtros e schemas OpenAPI.

---

## Estrutura do Projeto

```text
vagas/
├── .github/workflows/ci.yml        # CI (Ruff + Pytest em Python 3.11, 3.12 e 3.13)
├── docs/assets/etl-pipeline.svg    # Diagrama animado da Arquitetura Medallion
├── run.py                          # Entrypoint único (Web + CLI + Medallion Replay)
├── pyproject.toml                  # Metadados, dependências, Pytest e Ruff
├── src/vagas/
│   ├── config.py                   # Queries booleanas, tenants InHire e AppConfig
│   ├── models.py                   # Entidades de domínio + BronzeProcessingStatus
│   ├── text_utils.py               # Normalização Unicode, slugify e SHA-256 fingerprint
│   ├── schedule_window.py          # Cálculo de watermark incremental por fonte
│   ├── filters.py                  # Motor de classificação (nível, área tech, modalidade, tags)
│   ├── tweet_formatter.py          # Extração de UF, formatação limpa e Thread Packer (t.co)
│   ├── scanner.py                  # Orquestrador Medallion (Extract → Bronze → Silver + Replay)
│   ├── storage.py                  # SQLite WAL, tabelas Bronze/Silver e views Gold
│   ├── services/
│   │   ├── scan_runner.py          # Execução assíncrona desacoplada da camada HTTP
│   │   └── export_service.py       # Geração de CSV em memória
│   ├── sources/
│   │   ├── base.py                 # Contrato abstrato BaseJobSource
│   │   ├── protocols.py            # Protocols de inversão de dependência
│   │   ├── registry.py             # SourceRegistry + SourceContext (factories lazy)
│   │   ├── linkedin.py             # Coletor público anônimo do LinkedIn
│   │   ├── indeed.py               # Coletor GraphQL do Indeed Brasil
│   │   └── inhire.py               # Coletor paralelo multi-tenant do InHire
│   └── web/
│       ├── app.py                  # Factory create_app + composição do AppContainer
│       ├── dependencies.py         # Injeção de dependências e validação de filtros
│       ├── schemas.py              # Contratos Pydantic v2 expostos no OpenAPI
│       ├── state.py                # Estado thread-safe da varredura em andamento
│       ├── routers/                # Endpoints (jobs, scan, sources, inhire, medallion, system)
│       └── static/                 # Interface local de curadoria (@HTMLUIZA)
└── tests/                          # 32 testes (unitários, integração, Medallion e arquitetura)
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
- **Swagger / OpenAPI tipado:** `http://127.0.0.1:8000/docs`
- **Resumo Medallion (JSON):** `http://127.0.0.1:8000/api/medallion/summary`

### 3. Comandos via Terminal (CLI)

```powershell
# Inspecionar a próxima janela incremental de uma fonte
python run.py window --source linkedin

# Rodar varredura oficial (Extract -> Bronze -> Silver -> Gold)
python run.py scan --source linkedin
python run.py scan --source indeed
python run.py scan --source inhire
python run.py scan --source all

# Exibir métricas das camadas Bronze, Silver e Gold + funil de qualidade ETL
python run.py medallion

# Reprocessar offline Bronze -> Silver após ajustar filtros (zero requisições externas)
python run.py reprocess --source all
```

---

## Como Adicionar uma Nova Fonte (ex.: Gupy, Greenhouse, Lever)

1. Criar `src/vagas/sources/<nova_fonte>.py` herdando de `BaseJobSource`.
2. Registrar a factory em `build_default_registry()` dentro de [`src/vagas/sources/registry.py`](src/vagas/sources/registry.py).
3. Rodar `pytest -v` — o **CLI**, a **API**, a **camada Medallion** e a **nova aba na interface web** passam a funcionar automaticamente.

---

## Qualidade, Testes e CI

```powershell
# Executar toda a suíte de testes (unitários + Medallion + arquitetura)
.venv\Scripts\python.exe -m pytest -v

# Executar lint com Ruff
ruff check src tests run.py
```
