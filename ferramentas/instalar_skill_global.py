"""Copy the kit's Claude skill + slash commands into ~/.claude so they work from any folder.
Rewrites the kit-relative paths to absolute ones for this PC."""
import pathlib, re, sys

KIT = pathlib.Path(sys.argv[1])
KIT_POSIX = KIT.as_posix()
HOME_CLAUDE = pathlib.Path.home() / ".claude"
OUT_DIR = f"{KIT_POSIX}/output"

LOCAL_NOTE = f"""
> **Instalação local deste PC (Windows) — vale para qualquer pasta/conversa:**
> - Pasta do kit: `{KIT_POSIX}`
> - Script: `python "{KIT_POSIX}/scripts/scrape.py"` (use `python`, não `python3`, neste PC).
> - Iniciar o scraper: o **Docker Desktop precisa estar aberto** (o usuário prefere abri-lo
>   manualmente — se o health-check falhar, peça para ele abrir o Docker Desktop). Com o Docker aberto,
>   os containers sobem sozinhos; se não, rode `docker compose -f "{KIT_POSIX}/docker-compose.yml" up -d`.
> - **Salve os resultados** em `{OUT_DIR}/` passando `--out "{OUT_DIR}/<nome-descritivo>.csv"`
>   (a pasta é ignorada pelo git). Nunca deixe CSVs soltos na pasta da conversa atual.
> - O usuário é brasileiro: use `--lang pt` por padrão e responda em português.
> - Interface web para o usuário: http://localhost:8080
"""


def rewrite(text: str) -> str:
    text = text.replace("python3 scripts/scrape.py", f'python "{KIT_POSIX}/scripts/scrape.py"')
    text = text.replace("`scripts/scrape.py`", f"`{KIT_POSIX}/scripts/scrape.py`")
    text = text.replace("scripts/scrape.py --keywords-file", f'python "{KIT_POSIX}/scripts/scrape.py" --keywords-file')
    text = text.replace("`scripts/scrape.sh ", f'`bash "{KIT_POSIX}/scripts/scrape.sh" ')
    text = text.replace("`docker compose up -d` (from the kit root)", f'`docker compose -f "{KIT_POSIX}/docker-compose.yml" up -d`')
    text = text.replace("run `docker compose up -d` from the kit root", f'run `docker compose -f "{KIT_POSIX}/docker-compose.yml" up -d`')
    text = text.replace("`docker compose up -d`", f'`docker compose -f "{KIT_POSIX}/docker-compose.yml" up -d`')
    text = text.replace("`SETUP.md`", f"`{KIT_POSIX}/SETUP.md`")
    text = text.replace("`results-<id>.csv`", f"`{OUT_DIR}/<nome>.csv` (via `--out`)")
    return text


# Skill: insert the local note right after the H1 title.
src = (KIT / ".claude/skills/google-maps-scraper/SKILL.md").read_text(encoding="utf-8")
skill = rewrite(src)
skill = re.sub(r"(^# Google Maps Scraper\n)", lambda m: m.group(1) + LOCAL_NOTE, skill, count=1, flags=re.M)
dst = HOME_CLAUDE / "skills/google-maps-scraper/SKILL.md"
dst.parent.mkdir(parents=True, exist_ok=True)
dst.write_text(skill, encoding="utf-8")
print("skill ->", dst)

# Slash commands.
cmd_dir = HOME_CLAUDE / "commands"
cmd_dir.mkdir(parents=True, exist_ok=True)
for f in sorted((KIT / ".claude/commands").glob("*.md")):
    body = rewrite(f.read_text(encoding="utf-8"))
    body += f"\n\n(Instalação local: veja a nota no topo da skill `google-maps-scraper`. Kit em `{KIT_POSIX}`.)\n"
    (cmd_dir / f.name).write_text(body, encoding="utf-8")
    print("command ->", cmd_dir / f.name)

(KIT / "output").mkdir(exist_ok=True)
print("output dir ->", KIT / "output")
