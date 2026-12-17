"""Conector MCP local para o Google Maps Scraper Kit.

Deixa o Claude (aba Chat do Claude Desktop) buscar empresas no Google Maps usando o scraper
que roda no Docker em http://localhost:8080. Reaproveita funções do script oficial do kit
(scripts/scrape.py): geocodificação, campos de lead e busca de redes sociais.

Regras do kit respeitadas: uma busca por vez, e-mails ligados por padrão, só os campos úteis
de lead, resultados salvos em CSV no disco (não despejados inteiros no chat).
"""
import asyncio
import contextlib
import csv
import importlib.util
import io
import json
import math
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

from mcp.server.mcpserver import MCPServer

KIT = Path(os.environ.get("GMAPS_KIT_DIR", Path(__file__).resolve().parent.parent / "google-maps-scraper-kit"))
OUT_DIR = KIT / "output"
BASE = os.environ.get("SCRAPER_BASE_URL", "http://localhost:8080")

# Importa o script oficial do kit sem executar o main().
_spec = importlib.util.spec_from_file_location("gmaps_kit_scrape", KIT / "scripts" / "scrape.py")
kit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(kit)

LEAD = kit.LEAD  # title, phone, emails, website, category, address, review_rating, review_count
QUANTIDADE_PARA_DEPTH = {20: 1, 60: 5, 120: 10, 200: 20}  # mesma regra da interface web
JOINER = {"pt": "em", "en": "in", "es": "en"}

mcp = MCPServer(
    "google-maps-scraper",
    instructions=("Busca empresas (leads) no Google Maps via scraper local. Fluxo: buscar_empresas -> se "
                  "em_andamento, ver_resultados(job_id) até pronto. Uma busca por vez. Responda em português, "
                  "mostre tabela curta e o caminho do CSV."),
)


# ───────────────────────── helpers ─────────────────────────
def _api(method: str, path: str, body=None, timeout=30):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _online() -> bool:
    try:
        _api("GET", "/api/v1/jobs", timeout=5)
        return True
    except Exception:
        return False


OFFLINE_MSG = ("O scraper não está respondendo em http://localhost:8080. Peça ao usuário para abrir o "
               "Docker Desktop (os containers sobem sozinhos com ele) e tentar de novo em ~30 segundos.")


def _jobs():
    raw = _api("GET", "/api/v1/jobs")
    return json.loads(raw) or []


def _job(job_id: str):
    return json.loads(_api("GET", f"/api/v1/jobs/{job_id}"))


def _slug(text: str) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-").lower()[:60] or "busca"


def _zoom_for(meters: float, lat: float) -> int:
    v = math.log2((156543 * math.cos(lat * math.pi / 180) * 1000) / (2 * meters))
    return max(11, min(17, round(v)))


def _wait(job_id: str, seconds: int) -> str:
    deadline = time.time() + max(0, seconds)
    while True:
        status = str(_job(job_id).get("Status", "")).lower()
        if status in ("ok", "failed") or time.time() >= deadline:
            return status
        time.sleep(5)


def _results(job_id: str, socials: bool):
    raw = _api("GET", f"/api/v1/jobs/{job_id}/download", timeout=120)
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8", "replace"))))
    # remove duplicados (mesmo place_id / cid)
    seen, unique = set(), []
    for r in rows:
        key = r.get("place_id") or r.get("cid") or (r.get("title"), r.get("address"))
        if key in seen:
            continue
        seen.add(key)
        unique.append(r)
    results = [{k: r.get(k, "") for k in LEAD} for r in unique]
    fields = list(LEAD)
    if socials and results:
        with contextlib.redirect_stdout(sys.stderr):  # stdout é o canal do MCP
            kit.enrich_socials(results)
        fields += ["instagram", "facebook", "linkedin"]
    return results, fields


def _save(job_id: str, name: str, results, fields) -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"{_slug(name)}-{job_id[:8]}.csv"
    with open(path, "w", newline="", encoding="utf-8-sig") as f:  # utf-8-sig abre certo no Excel
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(results)
    return path


def _finish(job_id: str, socials: bool, limite: int) -> str:
    job = _job(job_id)
    name = job.get("Name") or "busca"
    results, fields = _results(job_id, socials)
    path = _save(job_id, name, results, fields)
    com_tel = sum(1 for r in results if r.get("phone"))
    com_email = sum(1 for r in results if r.get("emails"))
    return json.dumps({
        "status": "ok",
        "job_id": job_id,
        "busca": name,
        "total_empresas": len(results),
        "com_telefone": com_tel,
        "com_email": com_email,
        "arquivo_csv": str(path),
        "mostrando": min(limite, len(results)),
        "empresas": results[:limite],
        "dica": "Mostre ao usuário uma tabela curta (nome, telefone, e-mail, site, nota) e o caminho do CSV. "
                "Telefones/e-mails são dados pessoais: lembre da LGPD se ele for contatar.",
    }, ensure_ascii=False)


# ───────────────────────── tools ─────────────────────────
def _status_scraper_impl() -> str:
    """Verifica se o scraper local (Docker, http://localhost:8080) está no ar e se há busca em andamento."""
    if not _online():
        return OFFLINE_MSG
    jobs = _jobs()
    ativos = [j for j in jobs if str(j.get("Status", "")).lower() in ("pending", "working")]
    return json.dumps({"online": True, "total_buscas": len(jobs),
                       "em_andamento": [{"job_id": j.get("ID"), "busca": j.get("Name")} for j in ativos],
                       "interface_web": "http://localhost:8080"}, ensure_ascii=False)


def _buscar_empresas_impl(o_que: str, onde: str, quantidade: int = 60, buscar_emails: bool = True,
                    redes_sociais: bool = False, raio_km: float = 5, idioma: str = "pt",
                    tempo_max_min: int = 0) -> str:
    """Busca empresas no Google Maps (lista de clientes/leads) usando o scraper local.

    Args:
        o_que: tipo de negócio, ex. "dentista", "barbearia", "pizzaria".
        onde: bairro/cidade, ex. "Centro, Criciúma, SC".
        quantidade: aproximada — 20, 60, 120 ou 200 (mais = mais lento e mais risco de bloqueio do Google).
        buscar_emails: visita o site de cada empresa para achar e-mail (mais lento). Padrão: sim.
        redes_sociais: também procura Instagram/Facebook/LinkedIn no site de cada empresa (mais lento).
            Pergunte ao usuário antes, se ele não disse.
        raio_km: raio da área de busca em km (1 a 20).
        idioma: "pt", "en" ou "es".
        tempo_max_min: limite de tempo da busca em minutos (0 = automático, igual à interface web).

    A busca leva alguns minutos. Esta ferramenta espera ~45 s; se não terminar, devolve o job_id —
    chame `ver_resultados` com ele (pode chamar repetidas vezes) até ficar pronto.
    """
    if not _online():
        return OFFLINE_MSG
    ativos = [j for j in _jobs() if str(j.get("Status", "")).lower() in ("pending", "working")]
    if ativos:
        return json.dumps({"erro": "Já existe uma busca em andamento — o kit recomenda uma por vez para "
                                   "evitar bloqueio do Google. Use ver_resultados nela ou espere terminar.",
                           "em_andamento": [{"job_id": j.get("ID"), "busca": j.get("Name")} for j in ativos]},
                          ensure_ascii=False)

    qtd = min(QUANTIDADE_PARA_DEPTH, key=lambda q: abs(q - quantidade))
    depth = QUANTIDADE_PARA_DEPTH[qtd]
    raio_m = max(1, min(20, raio_km)) * 1000

    with contextlib.redirect_stdout(sys.stderr):
        coords = kit.geocode(onde)
    if not coords:
        return f"Não consegui localizar \"{onde}\" no mapa. Peça um local mais claro (ex.: 'Centro, Criciúma, SC')."
    lat, lon = coords

    termos = [t.strip() for t in o_que.split(",") if t.strip()]
    keywords = [f"{t} {JOINER.get(idioma, 'em')} {onde}" for t in termos]
    auto_secs = min(3600, max(300, len(termos) * (120 + depth * 40) * (2 if buscar_emails else 1)))
    nome = f"{', '.join(termos)} · {onde.split(',')[0].strip()}"
    body = {"name": nome, "keywords": keywords, "lang": idioma, "depth": depth, "email": buscar_emails,
            "lat": str(lat), "lon": str(lon), "zoom": _zoom_for(raio_m, float(lat)), "radius": int(raio_m),
            "fast_mode": False, "max_time": tempo_max_min * 60 if tempo_max_min > 0 else auto_secs}
    try:
        job_id = json.loads(_api("POST", "/api/v1/jobs", body)).get("id")
    except urllib.error.HTTPError as e:
        return f"Falha ao criar a busca: HTTP {e.code} — {e.read().decode()[:200]}"

    status = _wait(job_id, 45)
    if status == "ok":
        return _finish(job_id, redes_sociais, 30)
    if status == "failed":
        return "A busca falhou. Se repetir, o Google pode estar limitando seu IP: espere um pouco ou reduza a quantidade."
    return json.dumps({"status": "em_andamento", "job_id": job_id, "busca": nome,
                       "estimativa_min": round(body["max_time"] / 60),
                       "proximo_passo": f"Chame ver_resultados(job_id='{job_id}'"
                                        f"{', redes_sociais=True' if redes_sociais else ''}) até ficar pronto."},
                      ensure_ascii=False)


def _ver_resultados_impl(job_id: str, redes_sociais: bool = False, limite: int = 30) -> str:
    """Mostra o andamento ou os resultados de uma busca (espera até ~45 s se ainda estiver rodando).

    Quando pronta, salva um CSV (abre no Excel/Google Sheets) na pasta output do kit e devolve as
    primeiras `limite` empresas com os campos úteis: nome, telefone, e-mails, site, categoria,
    endereço, nota e nº de avaliações.
    """
    if not _online():
        return OFFLINE_MSG
    try:
        status = _wait(job_id, 45)
    except urllib.error.HTTPError as e:
        return f"Busca não encontrada (HTTP {e.code}). Use listar_buscas para ver os IDs."
    if status == "ok":
        return _finish(job_id, redes_sociais, max(1, limite))
    if status == "failed":
        return "Essa busca falhou (possível limite do Google). Tente de novo mais tarde ou com menos quantidade."
    return json.dumps({"status": status or "em_andamento", "job_id": job_id,
                       "proximo_passo": "Ainda rodando — chame ver_resultados de novo."}, ensure_ascii=False)


def _listar_buscas_impl() -> str:
    """Lista as buscas já feitas no scraper (ID, nome, status, data), mais recentes primeiro."""
    if not _online():
        return OFFLINE_MSG
    jobs = sorted(_jobs(), key=lambda j: j.get("Date", ""), reverse=True)
    return json.dumps([{"job_id": j.get("ID"), "busca": j.get("Name"), "status": j.get("Status"),
                        "data": j.get("Date")} for j in jobs], ensure_ascii=False)


def _apagar_busca_impl(job_id: str) -> str:
    """Apaga uma busca do scraper (libera espaço). Não apaga CSVs já salvos na pasta output.
    Confirme com o usuário antes de apagar."""
    if not _online():
        return OFFLINE_MSG
    try:
        _api("DELETE", f"/api/v1/jobs/{job_id}")
    except urllib.error.HTTPError as e:
        return f"Não consegui apagar (HTTP {e.code})."
    return f"Busca {job_id} apagada."


# ───────────────────────── registro (async; trabalho bloqueante roda em thread) ─────────────────────────

@mcp.tool()
async def status_scraper() -> str:
    """Verifica se o scraper local (Docker, http://localhost:8080) está no ar e se há busca em andamento."""
    return await asyncio.to_thread(_status_scraper_impl)


@mcp.tool()
async def buscar_empresas(o_que: str, onde: str, quantidade: int = 60, buscar_emails: bool = True,
                    redes_sociais: bool = False, raio_km: float = 5, idioma: str = "pt",
                    tempo_max_min: int = 0) -> str:
    """Busca empresas no Google Maps (lista de clientes/leads) usando o scraper local.

    Args:
        o_que: tipo de negócio, ex. "dentista", "barbearia", "pizzaria".
        onde: bairro/cidade, ex. "Centro, Criciúma, SC".
        quantidade: aproximada — 20, 60, 120 ou 200 (mais = mais lento e mais risco de bloqueio do Google).
        buscar_emails: visita o site de cada empresa para achar e-mail (mais lento). Padrão: sim.
        redes_sociais: também procura Instagram/Facebook/LinkedIn no site de cada empresa (mais lento).
            Pergunte ao usuário antes, se ele não disse.
        raio_km: raio da área de busca em km (1 a 20).
        idioma: "pt", "en" ou "es".
        tempo_max_min: limite de tempo da busca em minutos (0 = automático, igual à interface web).

    A busca leva alguns minutos. Esta ferramenta espera ~45 s; se não terminar, devolve o job_id —
    chame `ver_resultados` com ele (pode chamar repetidas vezes) até ficar pronto.
    """
    return await asyncio.to_thread(_buscar_empresas_impl, o_que=o_que, onde=onde, quantidade=quantidade, buscar_emails=buscar_emails, redes_sociais=redes_sociais, raio_km=raio_km, idioma=idioma, tempo_max_min=tempo_max_min)


@mcp.tool()
async def ver_resultados(job_id: str, redes_sociais: bool = False, limite: int = 30) -> str:
    """Mostra o andamento ou os resultados de uma busca (espera até ~45 s se ainda estiver rodando).

    Quando pronta, salva um CSV (abre no Excel/Google Sheets) na pasta output do kit e devolve as
    primeiras `limite` empresas com os campos úteis: nome, telefone, e-mails, site, categoria,
    endereço, nota e nº de avaliações.
    """
    return await asyncio.to_thread(_ver_resultados_impl, job_id=job_id, redes_sociais=redes_sociais, limite=limite)


@mcp.tool()
async def listar_buscas() -> str:
    """Lista as buscas já feitas no scraper (ID, nome, status, data), mais recentes primeiro."""
    return await asyncio.to_thread(_listar_buscas_impl)


@mcp.tool()
async def apagar_busca(job_id: str) -> str:
    """Apaga uma busca do scraper (libera espaço). Não apaga CSVs já salvos na pasta output.
    Confirme com o usuário antes de apagar."""
    return await asyncio.to_thread(_apagar_busca_impl, job_id=job_id)


if __name__ == "__main__":
    mcp.run()
