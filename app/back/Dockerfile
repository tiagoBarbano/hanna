# syntax=docker/dockerfile:1
# HANNA API — imagem da aplicação FastAPI (passo 1 do plano §7).

FROM python:3.12-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Ferramentas de backup/restauração (backup-restauracao — REQ-055/059):
# pg_dump/pg_restore e gpg (gnupg) usados por scripts/backup.sh (job no
# worker) e pelo RestoreRunner. O cliente PG é alinhado ao servidor
# suportado (pgvector/pgvector:pg16 — validação ao vivo AC-071: o dump
# PG17 emitia `SET transaction_timeout`, ignorado pelo servidor PG16);
# via repositório oficial PGDG.
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ca-certificates gnupg \
    && install -d /usr/share/postgresql-common/pgdg \
    && curl -fsSLo /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc \
        https://www.postgresql.org/media/keys/ACCC4CF8.asc \
    && echo "deb [signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.asc] https://apt.postgresql.org/pub/repos/apt trixie-pgdg main" \
        > /etc/apt/sources.list.d/pgdg.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client-16 \
    && rm -rf /var/lib/apt/lists/*

# Instalação das dependências primeiro (camada cacheável).
COPY pyproject.toml alembic.ini ./
COPY src ./src
# backup.sh mantém o modo restrito exigido pelo script (600); a propriedade
# é do usuário non-root do serviço (uid 10001), sem isso o worker (bash
# /app/scripts/backup.sh) não consegue ler o arquivo (AC-068).
COPY --chown=10001:10001 scripts ./scripts
# torch em build CPU: os serviços api/worker não têm GPU no compose (o
# llama-server com CUDA é profile opcional); evita a imagem CUDA de vários GB.
# O extra `embeddings` traz sentence-transformers (plano §2.6; RN-009).
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch \
    && pip install --no-cache-dir ".[embeddings]"

# Usuário non-root (princípio de menor privilégio; RNF-005/AC-018).
RUN useradd --create-home --uid 10001 hanna
USER hanna

# Modelo de embeddings pré-carregado na imagem: sem download em runtime
# (geração local determinística; RN-009). Nome = DEFAULT_EMBEDDING_MODEL
# (src/hanna/inference/embeddings.py); ao sobrescrever HANNA_EMBEDDINGS_MODEL,
# o modelo será baixado no primeiro uso.
ENV HF_HOME=/home/hanna/.cache/huggingface
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('paraphrase-multilingual-MiniLM-L12-v2')"

EXPOSE 8000

# Factory: as settings vêm exclusivamente do ambiente (sem segredos na imagem).
CMD ["uvicorn", "--factory", "hanna.main:create_app", "--host", "0.0.0.0", "--port", "8000"]
