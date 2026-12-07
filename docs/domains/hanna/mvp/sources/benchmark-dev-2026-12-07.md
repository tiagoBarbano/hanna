# Benchmark de inferência local — máquina dev (2026-12-07)

Evidência do passo 6 do plano de implementação HANNA (RN-010, seção 2.5/8).
Execução manual assistida, padrão do plano §6.1 — não é teste automatizado de
CI.

## 1. Ambiente

| Item | Valor |
|------|-------|
| Máquina | WSL2 (dev), NVIDIA GeForce RTX 4060 Laptop GPU |
| VRAM | 8188 MiB (8 GB) |
| GPU driver/runtime | Docker 28.0.4 + NVIDIA runtime (`nvidia-ctk`) |
| Servidor de inferência | `ghcr.io/ggml-org/llama.cpp:server-cuda` (imagem oficial) |
| Flags | `-c 8192 -ngl 99 --jinja` (contexto 8K, todas as camadas na GPU) |
| Python cliente | venv `app/back/.venv` (Python 3.13), httpx streaming |
| Data | 2026-12-07 |

## 2. Modelos avaliados

Dimensão planejada (plano §2.5): **Qwen 7–8B Q4_K_M** para a minipc de
produção (12 GB de VRAM). A máquina dev tem apenas 8 GB, então:

1. **Qwen2.5-7B-Instruct Q4_K_M** (mesma família/quantização da dimensão
   planejada; GGUF dividido em 2 partes, 4,68 GB no disco) — testado para
   verificar se cabe em 8 GB (ver seção 5).
2. **Qwen3-4B-Instruct-2507 Q4_K_M** (`lmstudio-community/
   Qwen3-4B-Instruct-2507-GGUF`, 2,50 GB) — modelo de referência para o
   benchmark de latência na dev (seções 3–4).

## 3. Benchmark — Qwen3-4B-Instruct-2507 Q4_K_M (GPU)

Metodologia: 3 prompts (curto/médio/longo) × 3 tentativas, warmup descartado;
streaming OpenAI-compatible com `stream_options.include_usage`; TTFT = tempo
até o primeiro delta de conteúdo; tokens/s via `usage.completion_tokens`.
Script: `/tmp/opencode/bench.py` (JSON bruto em `/tmp/opencode/
bench-qwen3-4b-q4km.json`).

| Prompt | TTFT (s) | tokens | tok/s (total) | tok/s (decodificação) | tempo total (s) |
|--------|----------|--------|---------------|------------------------|-----------------|
| curto (1 frase) | 0,015–0,019 | 9 | 69–73 | 72–75 | 0,12–0,13 |
| médio (3 frases) | 0,042–0,056 | 95–112 | 71 | 72–73 | 1,34–1,58 |
| longo (~200 palavras) | 0,052–0,066 | 285–301 | 71–72 | 72–73 | 4,00–4,20 |

Médias: **TTFT ≈ 0,04 s**, **≈ 71 tokens/s**, resposta longa completa em
**≈ 4,1 s**.

### Carregamento do modelo

| Métrica | Valor |
|---------|-------|
| Cold start (container → `/health` 200) | ≈ 2,4 s |
| Reinício (container → pronto) | **1,68 s** |
| Log do servidor | `model loaded` em 1,62 s após início do processo |
| VRAM em uso (modelo + KV 8K + compute) | **3988 MiB** |

## 4. Verificação contra a hipótese RN-010

| Meta (RN-010) | Medido (4B Q4_K_M, RTX 4060 8 GB) | Status |
|---------------|-----------------------------------|--------|
| TTFT ≤ 5 s | 0,015–0,066 s | ✅ confirmado (margem >75×) |
| ≥ 10 tokens/s | 69–75 tok/s | ✅ confirmado (margem >7×) |
| Resposta de chat ≤ 30 s | ~4,1 s para resposta longa (~300 tokens) | ✅ confirmado |

A hipótese de latência do plano §2.5 está **confirmada** para o modelo 4B na
máquina dev.

## 5. Teste com Qwen2.5-7B-Instruct Q4_K_M (dimensão planejada) em 8 GB

Contrariando a premissa do plano (§2.5: "7–8B Q4_K_M não cabe em 8 GB"), o
modelo **carregou com sucesso** na RTX 4060 Laptop de 8 GB:

| Métrica | Valor |
|---------|-------|
| Carga | GGUF dividido (2 partes, 4,68 GB), `-c 8192 -ngl 99 --jinja` |
| Tempo de carga (log do servidor) | **9,4 s** (cold start; ~7,7 s de carregamento de pesos) |
| VRAM em uso | **5140 MiB** (folga de ~3 GB em 8188 MiB) |
| TTFT (curto/médio/longo) | 0,023 / 0,030–0,038 / 0,048–0,056 s |
| Tokens/s (total) | ~50 (curto), ~50 (médio), 47–48 (longo) |
| Tokens/s (decodificação) | 47–52 |
| Resposta longa (~350–368 tokens) | **7,2–7,8 s** |

### Verificação contra RN-010 com o modelo planejado (7B Q4_K_M, 8 GB)

| Meta (RN-010) | Medido (7B) | Status |
|---------------|-------------|--------|
| TTFT ≤ 5 s | 0,023–0,056 s | ✅ confirmado |
| ≥ 10 tokens/s | 47–52 tok/s | ✅ confirmado (margem >4×) |
| Resposta de chat ≤ 30 s | ~7,8 s (resposta longa) | ✅ confirmado |

Observações:

- A premissa de "não cabe" não se confirmou **com contexto 8192**; com 16K o
  KV cache dobria (~+0,5 GB) e a folga diminui, mas os números medidos não
  indicam risco em 8 GB. A validação final continua sendo o benchmark na
  minipc de produção (12 GB), conforme plano §8.
- O modelo de produção planejado (Qwen 7–8B Q4_K_M) atende RN-010 já em
  hardware **um degrau abaixo** do alvo (dev 8 GB vs produção 12 GB).

## 6. Deviação e recomendação ao Product Owner

- **Sem desvio de modelo para produção:** o benchmark mostrou que o
  Qwen2.5-7B-Instruct Q4_K_M (dimensão planejada no plano §2.5) cabe em 8 GB
  e cumpre RN-010 com folga. A decisão de modelo/quantização do plano
  permanece intacta — nada mudou por conta própria.
- **Uso do 4B na dev:** o Qwen3-4B-Instruct-2507 Q4_K_M foi benchmarked como
  referência adicional de latência (carga mais rápida: 1,68 s vs 9,4 s); é
  opção válida para dev/testes funcionais onde a iteração rápida importa, mas
  **não substitui a validação do 7B na minipc de produção**.
- Recomendação ao PO: repetir este benchmark na minipc de produção (12 GB)
  antes do fechamento do plano (§8), com contexto 8–16K; os números de dev
  sugerem alta probabilidade de confirmação.
- Downloads de modelo para benchmark são configuração de dev documentada
  (HF: `Qwen/Qwen2.5-7B-Instruct-GGUF`,
  `lmstudio-community/Qwen3-4B-Instruct-2507-GGUF`); em produção o modelo
  fica no volume local da minipc, sem serviço externo (RN-009).
