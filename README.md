# Google Scraper — listas de empresas do Google Maps

Monta listas de empresas (nome, telefone, e-mail, site, endereço, nota) a partir do Google Maps,
rodando um scraper **no seu próprio computador**, com três formas de uso:

1. **Interface web** — http://localhost:8080 (mapa, filtros, exportar para Excel/Sheets).
2. **Terminal** — `python google-maps-scraper-kit/scripts/scrape.py ...`
3. **Pelo Claude** — na aba Code (skill + comandos `/scrape`) e na aba Chat (conector MCP local).

Baseado no [google-maps-scraper-kit](https://github.com/vzbaggio/google-maps-scraper-kit), que por sua
vez usa o [gosom/google-maps-scraper](https://github.com/gosom/google-maps-scraper) (MIT, © Georgios
Komninos). Veja `google-maps-scraper-kit/CREDITS.md` e `LICENSE`.

## Estrutura

```
google-maps-scraper-kit/   o kit (Docker + interface web + scripts + skill do Claude)
gmaps-mcp/                 conector MCP para usar o scraper na aba Chat do Claude Desktop
ferramentas/               instalar_skill_global.py — copia a skill/comandos para ~/.claude
```

## Requisitos (Windows)

- **Docker Desktop** (precisa do WSL2) — roda o scraper.
- **Python 3.10+** — scripts de terminal e conector MCP.

## Instalação

```powershell
# 1. Subir o scraper (com o Docker Desktop aberto)
cd google-maps-scraper-kit
docker compose up -d
curl.exe http://localhost:8080/api/v1/jobs     # deve responder (null ou [])
```

Abra http://localhost:8080 no navegador.

### Atalho na Área de Trabalho

`ferramentas/abrir-google-scraper.ps1` abre o Docker Desktop se estiver fechado, espera o scraper
subir e abre http://localhost:8080. Para criar um atalho com o ícone `ferramentas/google-scraper.ico`,
aponte-o para:

```
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "<caminho>\ferramentas\abrir-google-scraper.ps1"
```

### Busca pelo terminal

```powershell
python google-maps-scraper-kit/scripts/scrape.py "dentistas em Criciúma SC" --city "Criciúma, SC" --depth 1 --lang pt --out google-maps-scraper-kit/output/dentistas.csv
```

`--no-email` deixa mais rápido; `--socials` também busca Instagram/Facebook/LinkedIn.

### Claude Code em qualquer pasta (skill global)

```powershell
python ferramentas/instalar_skill_global.py "<caminho absoluto>/google-maps-scraper-kit"
```

### Aba Chat do Claude Desktop (conector MCP)

```powershell
cd gmaps-mcp
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Adicione em `claude_desktop_config.json` (Configurações → Desenvolvedor → Editar configuração):

```json
"mcpServers": {
  "google-maps-scraper": {
    "command": "<caminho>\\gmaps-mcp\\.venv\\Scripts\\python.exe",
    "args": ["<caminho>\\gmaps-mcp\\server.py"]
  }
}
```

Feche o Claude Desktop por completo (ícone perto do relógio → Sair) e abra de novo.
Ferramentas: `buscar_empresas`, `ver_resultados`, `listar_buscas`, `status_scraper`, `apagar_busca`.

## Uso responsável

- Uma busca por vez; comece pequeno. Uso pesado sem proxies pode fazer o Google bloquear seu IP
  temporariamente.
- Raspar o Google Maps vai contra os Termos do Google — use com moderação.
- Telefones e e-mails são **dados pessoais**: siga a LGPD ao guardar ou contatar.
- Os resultados (`*.csv`, `output/`) **não** vão para o git.
