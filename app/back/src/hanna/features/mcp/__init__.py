"""Feature de integrações MCP (servidor read-only + conectores externos).

Passo 2 do plano §7: vault de credenciais, convenção de nomes
``server__tool`` e tokens bearer do servidor MCP.
Passo 3: superfície do servidor MCP (``server.py``/``tools.py`` — 5
ferramentas read-only), middleware bearer fail-closed (``server_auth.py``),
montagem em ``/mcp`` e admin de tokens/configuração (``router.py``).
"""
