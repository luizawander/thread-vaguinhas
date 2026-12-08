# Radar de Vagas Tech (X/Twitter)

Projeto em Python para capturar, filtrar e curar vagas de **Estágio, Trainee e Júnior na área de Tecnologia (Brasil)** com foco em divulgação no **X/Twitter** no ciclo **Terça ↔ Sexta**.

## Como funciona a janela Terça ↔ Sexta

- Cada varredura oficial grava o horário exato de encerramento (`window_end`) no SQLite (`data/vagas.db`) em horário de Brasília (`America/Sao_Paulo`).
- **Modo `Automático` (padrão):**
  - Na **primeira execução**, volta automaticamente para o último marco do ciclo Terça/Sexta às `09:00` (ex: na terça, busca desde a sexta anterior; na sexta, busca desde a terça anterior).
  - Nas **execuções seguintes**, busca exatamente do horário final da última varredura oficial até o horário da busca atual:
    - Busca de **Terça**: `horário da busca de Sexta -> horário atual de Terça`
    - Busca de **Sexta**: `horário da busca de Terça -> horário atual de Sexta`
- **Deduplicação:** cada vaga é indexada por `(source, external_id)`. Mesmo com margem de segurança de 30 minutos no parâmetro `f_TPR` do LinkedIn, nenhuma vaga já coletada volta a aparecer como nova.
- **Modo de teste:** você pode desmarcar `"Marcar como busca oficial"` (ou usar `--test-run` no CLI) para fazer testes sem mover o ponteiro da janela oficial.

## Como rodar

### 1. Ativar o ambiente virtual (Windows PowerShell)

```powershell
.venv\Scripts\Activate.ps1
```

### 2. Abrir a interface web de curadoria

```powershell
python run.py
```

Acesse `http://127.0.0.1:8000` no navegador para:
- Ver exatamente qual janela temporal será varrida
- Disparar a coleta no LinkedIn com acompanhamento em tempo real
- Filtrar por nível (Estágio, Trainee, Júnior), modalidade (Remoto, Híbrido, Presencial) e status
- Editar, copiar o tweet (com contador oficial de 280 caracteres, contando URLs como 23 chars) ou abrir direto no compositor do X
- Exportar para CSV

### 3. Comandos úteis via terminal (CLI)

```powershell
# Ver a próxima janela calculada para uma fonte específica
python run.py window --source linkedin
python run.py window --source indeed

# Rodar uma varredura oficial em uma fonte ou em todas
python run.py scan --source linkedin
python run.py scan --source indeed
python run.py scan --source inhire
python run.py scan --source all

# Rodar uma varredura de teste (últimas 24h, sem alterar o ponteiro oficial)
python run.py scan --source indeed --mode custom --hours 24 --pages 1 --test-run
```

## Arquitetura extensível para novas fontes

Todas as fontes implementam `BaseJobSource` em `src/vagas/sources/base.py` (já temos **LinkedIn**, **Indeed** e **InHire**). Para adicionar **Gupy**, **Greenhouse** ou **Lever** no futuro, basta criar um novo arquivo em `src/vagas/sources/` e registrá-lo em `build_default_registry()` (`src/vagas/sources/registry.py`) — tanto o CLI (`run.py`) quanto a interface web passam a reconhecê-la automaticamente!

## Testes

```powershell
.venv\Scripts\python.exe -m pytest -v
```
