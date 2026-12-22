import os
import shutil
from pathlib import Path

try:
    from dotenv import dotenv_values
except ImportError as e:
    raise ImportError(
        "Please install dotenv: `pip install -U python-dotenv`"
    ) from e
try:
    from invoke import task
except ImportError as e:
    raise ImportError(
        "Please install invoke: `pip install invoke`"
    ) from e

ENV = {**dotenv_values(os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env')), **os.environ}

DOCKER_COMPOSE_FILE = ENV.get('DOCKER_COMPOSE_FILE') or 'docker-compose.local.yml'
DOCKER_COMPOSE_FILE = "-f " + DOCKER_COMPOSE_FILE
PROJECT_NAME = ENV.get('PROJECT_NAME') or 'estat_gateway'

APP_CONTAINER_NAME = f"{PROJECT_NAME}_nginx"

DOCKER_COMPOSE_CMD = "docker compose" if shutil.which('docker') else "docker-compose"

HAS_CERTBOT = 'local' not in DOCKER_COMPOSE_FILE

ALL_SERVICES = "nginx" + (" certbot" if HAS_CERTBOT else "")

# Windows'da pty yo'q
PTY = os.name != 'nt'


@task
def build(c):
    """Build Docker containers"""
    c.run(f"{DOCKER_COMPOSE_CMD} {DOCKER_COMPOSE_FILE} build", pty=PTY)


@task(help={
    'service': 'Service name (by default: nginx)',
    'all': 'Start all services (nginx, certbot)',
    'detach': 'Run containers in the background',
})
def up(c, detach=True, service="nginx", all=False):
    """Start Docker containers"""
    cmd = f"{DOCKER_COMPOSE_CMD} {DOCKER_COMPOSE_FILE} up {ALL_SERVICES if all else service}"
    if detach:
        cmd = f"{cmd} -d"
    c.run(cmd, pty=PTY)


@task(help={
    'remove_volumes': 'Remove volumes associated with the containers'
})
def down(c, remove_volumes=False):
    """Stop Docker containers.

    Diqqat: umumiy tarmoqni o'chirish uchun avval core/auth ham to'xtatilgan bo'lishi kerak.
    """
    cmd = f"{DOCKER_COMPOSE_CMD} {DOCKER_COMPOSE_FILE} down"
    if remove_volumes:
        cmd = f"{cmd} -v"
    c.run(cmd, pty=PTY)


@task(help={'service': 'Service name (by default: nginx)'})
def restart(c, service="nginx"):
    """Restart Docker container"""
    c.run(f"{DOCKER_COMPOSE_CMD} {DOCKER_COMPOSE_FILE} restart {service}", pty=PTY)


@task
def reload(c):
    """nginx konfiguratsiyasini tekshirib, to'xtatmasdan qayta yuklaydi"""
    c.run(f"docker exec {APP_CONTAINER_NAME} nginx -t", pty=PTY)
    c.run(f"docker exec {APP_CONTAINER_NAME} nginx -s reload", pty=PTY)


@task(help={'service': 'Service name (by default: nginx)'})
def update(c, service="nginx"):
    """Rebuild and restart"""
    build(c)
    c.run(f"{DOCKER_COMPOSE_CMD} {DOCKER_COMPOSE_FILE} up -d --force-recreate {service}", pty=PTY)


@task(help={
    'tail': 'Number of lines to show from the end of the logs',
    'follow': 'Follow the logs',
    'container': 'Container name',
})
def logs(c, tail=50, follow=True, container=None):
    """Show logs of Docker containers"""
    cmd = f"{DOCKER_COMPOSE_CMD} {DOCKER_COMPOSE_FILE} logs"
    if container:
        cmd = f"{cmd} {container}"
    if follow:
        cmd = f"{cmd} -f"
    if tail:
        cmd = f"{cmd} --tail {tail}"
    c.run(cmd, pty=PTY)


@task
def shell(c):
    """Open a shell in the nginx container"""
    c.run(f"docker exec -it {APP_CONTAINER_NAME} sh", pty=PTY)


@task
def network(c):
    """Umumiy tarmoqqa ulangan konteynerlar"""
    name = ENV.get('SHARED_NETWORK') or 'estat_shared_net'
    c.run(f'docker network inspect {name} --format "{{{{range .Containers}}}}{{{{.Name}}}} {{{{end}}}}"', pty=PTY)


# ============================================================================
# Barcha mikroservislarni boshqarish (inv run all / inv stop all / inv ps)
# ============================================================================

BASE_DIR = Path(__file__).resolve().parent
SERVICES_ROOT = BASE_DIR.parent

# Ishga tushirish tartibi muhim: gateway umumiy tarmoqni (estat_shared_net) yaratadi,
# admin auth/core/inspector DB larga ulanadi, monitoring hammasidan keyin.
SERVICES = {
    "gateway": BASE_DIR,
    "core": SERVICES_ROOT / "estat-core",
    "auth": SERVICES_ROOT / "estat-auth",
    "inspector": SERVICES_ROOT / "estat-inspector-service",
    "admin": SERVICES_ROOT / "estat-admin",
    "monitoring": SERVICES_ROOT / "estat-monitoring",
}

# Docker servisi emas, lekin servislar build paytida ishlatadigan umumiy repo (git-* buyruqlari ularni ham oladi)
LIBRARIES = {
    "protos": SERVICES_ROOT / "estat-protos",
}


def _compose(name):
    """Servis uchun `docker compose [-f ...]` buyrug'i."""
    if name == "gateway":
        return f"{DOCKER_COMPOSE_CMD} {DOCKER_COMPOSE_FILE}"
    return DOCKER_COMPOSE_CMD


def _resolve(target):
    """'all' yoki 'core,auth' -> [(nom, papka), ...] (to'g'ri tartibda)."""
    if target in (None, "", "all"):
        names = list(SERVICES)
    else:
        names = [n.strip() for n in target.split(",") if n.strip()]
        unknown = [n for n in names if n not in SERVICES]
        if unknown:
            raise SystemExit(f"Noma'lum servis: {', '.join(unknown)}. Mavjud: all, {', '.join(SERVICES)}")
        names = [n for n in SERVICES if n in names]
    result = []
    for n in names:
        path = SERVICES[n]
        if not path.is_dir():
            print(f"[!] {n}: {path} topilmadi - o'tkazib yuborildi")
            continue
        result.append((n, path))
    return result


def _banner(text):
    print(f"\n{'=' * 60}\n>>> {text}\n{'=' * 60}", flush=True)


@task(
    positional=["target"],
    help={
        "target": "all (default) yoki vergul bilan: gateway,core,auth,inspector,admin,monitoring",
        "build": "Ishga tushirishdan oldin image larni qayta build qilish (ketma-ket)",
    },
)
def run(c, target=None, build=False):
    """Servislarni tartib bilan ishga tushiradi: inv run all | inv run core,auth | inv run all --build"""
    for name, path in _resolve(target):
        _banner(f"{name} ishga tushirilmoqda ({path.name})")
        with c.cd(str(path)):
            c.run(f"{_compose(name)} up -d{' --build' if build else ''}", pty=PTY)
    _banner("Tayyor")
    ps(c, target)


@task(help={"build": "Image larni qayta build qilish"})
def run_all(c, build=False):
    """Barcha servislarni ishga tushiradi (inv run all bilan bir xil)"""
    run(c, "all", build=build)


@task(
    positional=["target"],
    help={
        "target": "all (default) yoki vergul bilan servis nomlari",
        "remove_volumes": "Volume larni ham o'chirish (DIQQAT: ma'lumotlar o'chadi)",
    },
)
def stop(c, target=None, remove_volumes=False):
    """Servislarni teskari tartibda to'xtatadi: inv stop all | inv stop core"""
    for name, path in reversed(_resolve(target)):
        _banner(f"{name} to'xtatilmoqda")
        with c.cd(str(path)):
            c.run(f"{_compose(name)} down{' -v' if remove_volumes else ''}", pty=PTY, warn=True)


@task
def stop_all(c):
    """Barcha servislarni to'xtatadi (inv stop all bilan bir xil)"""
    stop(c, "all")


@task(positional=["target"], help={"target": "all (default) yoki vergul bilan servis nomlari"})
def build_all(c, target=None):
    """Image larni ketma-ket build qiladi"""
    for name, path in _resolve(target):
        _banner(f"{name} build qilinmoqda")
        with c.cd(str(path)):
            c.run(f"{_compose(name)} build", pty=PTY)


@task(help={"target": "all (default) yoki vergul bilan servis nomlari"})
def ps(c, target=None):
    """Servislar konteynerlari holati"""
    for name, path in _resolve(target):
        print(f"\n--- {name} ---", flush=True)
        with c.cd(str(path)):
            c.run(f"{_compose(name)} ps", pty=PTY, warn=True)


import re

DB_SERVICES = ("core", "auth", "inspector", "admin")

_REV_RE = re.compile(r"^revision\s*(?::[^=]+)?=\s*['\"]([\w-]+)['\"]", re.M)
_DOWN_RE = re.compile(r"^down_revision\s*(?::[^=]+)?=\s*(.+)$", re.M)

DB_STATS_SQL = (
    "select current_setting('server_version'), "
    "pg_size_pretty(pg_database_size(current_database())), "
    "(select count(*) from information_schema.tables where table_schema not in ('pg_catalog','information_schema')), "
    "(select count(*) from pg_stat_activity where datname = current_database()), "
    "current_setting('max_connections'), "
    "(select count(*) from pg_stat_activity where datname = current_database() and state <> 'idle' "
    "and now() - query_start > interval '5 minutes'), "
    "(select deadlocks from pg_stat_database where datname = current_database()), "
    "to_regclass('public.alembic_version') is not null"
)


def _sh(c, cmd):
    """Buyruqni jim bajaradi: (ok, natija)."""
    r = c.run(cmd, hide=True, warn=True, pty=False)
    return r.ok, (r.stdout or "").strip() or (r.stderr or "").strip()


def _container(c, name):
    """(holat, health, restartlar soni) yoki None - konteyner yo'q bo'lsa."""
    fmt = "{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{end}}|{{.RestartCount}}"
    ok, out = _sh(c, f'docker inspect -f "{fmt}" {name}')
    if not ok:
        return None
    status, health, restarts = (out.split("|") + ["", "", "0"])[:3]
    return status, health, int(restarts or 0)


def _psql(c, container, user, db, sql):
    return _sh(c, f'docker exec {container} psql -U {user} -d {db} -tAX -F "|" -c "{sql}"')


def _migration_files(path):
    """alembic.ini dagi version_locations bo'yicha (barcha revisionlar, head'lar). alembic.ini yo'q bo'lsa (None, None)."""
    ini = path / "app" / "alembic.ini"
    if not ini.is_file():
        return None, None
    text = ini.read_text(encoding="utf-8")
    m = re.search(r"^version_locations\s*=(.*?)(?=^\S|\Z)", text, re.M | re.S)
    locations = m.group(1).split() if m else []
    revisions, parents = set(), set()
    for loc in locations:
        folder = Path(loc.replace("%(here)s", str(ini.parent)))
        for f in folder.glob("*.py"):
            src = f.read_text(encoding="utf-8", errors="ignore")
            rev = _REV_RE.search(src)
            if not rev:
                continue
            revisions.add(rev.group(1))
            down = _DOWN_RE.search(src)
            if down:
                parents.update(re.findall(r"['\"]([\w-]+)['\"]", down.group(1)))
    return revisions, revisions - parents


def _check_container(report, c, name, container):
    state = _container(c, container)
    if state is None:
        report("FAIL", f"{container} konteyneri yo'q")
        return None
    status, health, restarts = state
    if status != "running" or health not in ("", "healthy"):
        level = "FAIL"
    elif restarts:
        level = "WARN"
    else:
        level = "OK"
    report(level, f"{container}: {status}{' / ' + health if health else ''}, restartlar: {restarts}")
    return state


def _check_admin(report, c, project):
    container = f"{project}_app"
    state = _check_container(report, c, "admin", container)
    if not state or state[0] != "running":
        return
    ok, _ = _sh(c, f"docker exec {container} python manage.py migrate --check")
    if ok:
        report("OK", "Django migratsiyalari (core bazasida) to'liq qo'llangan")
        return
    _, plan = _sh(c, f"docker exec {container} python manage.py showmigrations --plan")
    pending = [line.strip()[4:] for line in plan.splitlines() if line.strip().startswith("[ ]")]
    report("WARN", f"Qo'llanmagan Django migratsiyalari: {len(pending)} ta "
                   f"({', '.join(pending[:5])}) -> python manage.py migrate")


def _check_postgres(report, c, path, env, project):
    _check_container(report, c, None, f"{project}_app")

    db_container = f"{project}_db"
    user, db = env.get("DB_USER") or project, env.get("DB_NAME") or project
    state = _check_container(report, c, None, db_container)
    if not state or state[0] != "running":
        return

    ok, out = _sh(c, f"docker exec {db_container} pg_isready -U {user} -d {db}")
    if not ok:
        report("FAIL", f"pg_isready: {out}")
        return

    ok, out = _psql(c, db_container, user, db, DB_STATS_SQL)
    if not ok:
        report("FAIL", f"So'rov bajarilmadi: {out.splitlines()[-1] if out else ''}")
        return
    version, size, tables, conns, max_conns, long_q, deadlocks, has_alembic = out.split("|")
    report("OK", f"PostgreSQL {version.split()[0]}, hajmi {size}, jadvallar: {tables}")
    report("WARN" if int(conns) > 0.8 * int(max_conns) else "OK", f"Ulanishlar: {conns}/{max_conns}")
    if int(long_q):
        report("WARN", f"5 daqiqadan uzoq ishlayotgan so'rovlar: {long_q}")
    if int(deadlocks or 0):
        report("WARN", f"Deadlock'lar (statistika boshidan): {deadlocks}")

    # --- alembic migratsiyalari: bazadagi alembic_version <-> kod ichidagi fayllar ---
    revisions, heads = _migration_files(path)
    if revisions is None:
        report("WARN", "alembic.ini topilmadi, migratsiyalar tekshirilmadi")
        return
    applied = set()
    if has_alembic == "t":
        _, out = _psql(c, db_container, user, db, "select version_num from alembic_version")
        applied = set(out.split())
    unknown = applied - revisions
    if unknown:
        report("FAIL", f"Bazada kodda yo'q migratsiya bor: {', '.join(sorted(unknown))} "
                       f"(app 'Can't locate revision' bilan yiqiladi)")
    elif applied != heads:
        report("WARN", f"Qo'llanmagan migratsiyalar bor (head: {', '.join(sorted(heads - applied))}) "
                       f"-> alembic upgrade heads")
    elif not revisions:
        report("OK", "Migratsiyalar: hali yo'q (kodda ham, bazada ham)")
    else:
        report("OK", f"Migratsiyalar oxirgi holatda: {', '.join(sorted(applied))}")


@task(help={"target": "all (default) yoki vergul bilan: core,auth,inspector,admin"})
def db_check(c, target=None):
    """Postgres'li servislarni tekshiradi (konteynerlar, ulanish, migratsiyalar) va xulosa beradi"""
    names = [n for n, _ in _resolve(target) if n in DB_SERVICES]
    if not names:
        raise SystemExit(f"Tekshiriladigan servis yo'q. Mavjud: {', '.join(DB_SERVICES)}")
    results = {}  # servis -> [(daraja, xabar)]
    marks = {"OK": "[ OK ]", "WARN": "[WARN]", "FAIL": "[FAIL]"}

    for name in names:
        path = SERVICES[name]
        env = dotenv_values(path / ".env")
        project = env.get("PROJECT_NAME") or name
        results[name] = []

        def report(level, msg, _name=name):
            results[_name].append((level, msg))
            print(f"  {marks[level]} {msg}", flush=True)

        _banner(f"{name} ({path.name})")
        if name == "admin":
            _check_admin(report, c, project)
        else:
            _check_postgres(report, c, path, env, project)

    _banner("XULOSA")
    fails = warns = 0
    for name, items in results.items():
        levels = {lvl for lvl, _ in items}
        worst = "FAIL" if "FAIL" in levels else "WARN" if "WARN" in levels else "OK"
        fails += worst == "FAIL"
        warns += worst == "WARN"
        problems = [msg for lvl, msg in items if lvl != "OK"]
        print(f"  {name:<10} {worst:<5} {'; '.join(problems) if problems else 'hammasi joyida'}")
    print(f"\n  Jami: {len(results)} servis, {fails} tasida xato, {warns} tasida ogohlantirish")
    if fails:
        raise SystemExit(1)



import json
import subprocess
import sys
import urllib.error
import urllib.request

API_SERVICES = {"auth": "/auth", "core": "/core", "inspector": "/inspector"}

EXPECTED_PUBLIC = (
    re.compile(r"^/$"),
    re.compile(r"^/(docs|redoc|openapi\.json|docs/oauth2-redirect)$"),
    re.compile(r"^/api/v\d+/common/health/$"),
    re.compile(r"^/api/v\d+/auth/(login|refresh|register|logout)/$"),
)

EXTRA_PATHS = ("/metrics",)

SAFE_METHODS = ("GET", "HEAD", "OPTIONS")

_ROUTES_SCRIPT = r"""
import json, sys, logging
logging.disable(logging.CRITICAL)
from main import app
a = app()
top = []
for r in a.routes:
    path = getattr(r, "path", None)
    if path is None:
        continue
    top.append({"kind": type(r).__name__, "path": path, "methods": sorted(getattr(r, "methods", None) or []),
                "in_schema": getattr(r, "include_in_schema", True)})
sys.stdout.write("@@JSON@@" + json.dumps({"openapi": a.openapi(), "routes": top}))
"""


def _load_routes(container):
    """Konteyner ichidan openapi + route'lar. Xato bo'lsa (None, xabar)."""
    try:
        r = subprocess.run(["docker", "exec", "-i", container, "python", "-"], input=_ROUTES_SCRIPT,
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, str(e)
    if "@@JSON@@" not in r.stdout:
        return None, (r.stderr.strip().splitlines() or ["javob yo'q"])[-1]
    return json.loads(r.stdout.split("@@JSON@@", 1)[1]), None


def _dummy(param):
    schema = param.get("schema") or {}
    kind, fmt = schema.get("type"), schema.get("format")
    if not kind and schema.get("anyOf"):
        kind = schema["anyOf"][0].get("type")
    if kind == "integer":
        return "0"
    if fmt == "uuid":
        return "00000000-0000-0000-0000-000000000000"
    return "api-check"


def _probe(url, method, with_body=False):
    """Token'siz so'rov. Natija: (status, javob boshi). Redirect kuzatilmaydi."""
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    data, headers = None, {"Accept": "application/json", "User-Agent": "estat-api-check"}
    if with_body:
        data, headers["Content-Type"] = b"x", "text/plain"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    opener = urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(req, timeout=15) as resp:
            return resp.status, resp.read(200).decode("utf-8", "ignore")
    except urllib.error.HTTPError as e:
        return e.code, (e.read(200) or b"").decode("utf-8", "ignore")
    except (urllib.error.URLError, OSError) as e:
        return None, str(getattr(e, "reason", e))


def _verdict(status, declared):
    if status is None:
        return "ERROR"
    if status in (401, 403):
        return "PROTECTED"
    if status in (502, 503, 504):
        return "ERROR"
    if status == 404 and declared is None:
        return "NOT_FOUND"
    return "OPEN"


@task(help={
    "target": "all (default) yoki vergul bilan: auth,core,inspector",
    "probe_unsafe": "Body'siz POST/PUT/PATCH/DELETE larni ham real so'rov bilan tekshirish (DIQQAT: ochiq bo'lsa bajariladi)",
    "verbose": "Himoyalangan endpointlarni ham ko'rsatish",
})
def api_check(c, target=None, probe_unsafe=False, verbose=False):
    """Barcha API'larni token'siz chaqirib, qaysilari autentifikatsiya talab qilmasligini aniqlaydi"""
    base = f"http://localhost:{ENV.get('NGINX_PORT') or 80}"
    names = [n for n, _ in _resolve(target) if n in API_SERVICES] if target else list(API_SERVICES)
    if not names:
        raise SystemExit(f"Tekshiriladigan servis yo'q. Mavjud: {', '.join(API_SERVICES)}")

    labels = {"PROTECTED": "himoyalangan", "OPEN": "OCHIQ", "ERROR": "xato", "NOT_FOUND": "yo'q",
              "SKIPPED": "tekshirilmadi"}
    findings = []

    for name in names:
        prefix = API_SERVICES[name]
        env = dotenv_values(SERVICES[name] / ".env")
        container = f"{env.get('PROJECT_NAME') or name}_app"
        _banner(f"{name}  ({base}{prefix})")

        data, err = _load_routes(container)
        if data is None:
            print(f"  [FAIL] {container} dan route'larni olib bo'lmadi: {err}")
            findings.append((name, "-", "-", "ERROR", None, f"route'lar olinmadi: {err}", False))
            continue

        endpoints = []
        for path, ops in data["openapi"].get("paths", {}).items():
            for method, op in ops.items():
                if method.upper() in ("GET", "POST", "PUT", "PATCH", "DELETE"):
                    endpoints.append((method.upper(), path, op))
        known = {p for _, p, _ in endpoints}
        mounts = []
        for r in data["routes"]:
            if r["kind"] == "Mount":
                mounts.append(r["path"])
            elif r["path"] not in known and r["methods"]:
                method = "GET" if "GET" in r["methods"] else r["methods"][0]
                endpoints.append((method, r["path"], None))
                known.add(r["path"])
        endpoints += [("GET", p, None) for p in EXTRA_PATHS if p not in known]
        endpoints += [("GET", m.rstrip("/") + "/", None) for m in mounts]

        print(f"  {len(endpoints)} ta endpoint (openapi + yashirin + mount)")
        print(f"  {'METHOD':<7} {'STATUS':<6} {'NATIJA':<13} YO'L")
        for method, path, op in endpoints:
            declared = bool(op.get("security")) if op is not None else None
            url_path = path
            for param in (op or {}).get("parameters", []):
                if param.get("in") == "path":
                    url_path = url_path.replace("{" + param["name"] + "}", _dummy(param))
            has_body = bool((op or {}).get("requestBody"))
            note = ""

            if method not in SAFE_METHODS and not has_body and not probe_unsafe:
                verdict, status = "SKIPPED", None
                note = "openapi: " + ("token talab qiladi" if declared else "token TALAB QILMAYDI") + \
                       " (real tekshirish: --probe-unsafe)"
                if not declared:
                    verdict = "OPEN"
            else:
                status, body = _probe(base + prefix + url_path, method, with_body=method not in SAFE_METHODS)
                verdict = _verdict(status, declared)
                if verdict == "OPEN" and declared:
                    note = "openapi'da token bor, lekin token'siz ham javob berdi (ixtiyoriy auth?)"
                elif verdict == "ERROR":
                    note = body[:80]

            public_ok = any(rx.match(path) for rx in EXPECTED_PUBLIC)
            if verdict == "OPEN" and public_ok:
                note = note or "kutilgan ochiq yo'l"
            findings.append((name, method, prefix + path, verdict, status, note, public_ok))
            if verbose or verdict != "PROTECTED":
                print(f"  {method:<7} {str(status or '-'):<6} {labels[verdict]:<13} {prefix}{path}  {note}".rstrip())

    # --- xulosa ---
    _banner("XULOSA")
    total = len([f for f in findings if f[1] != "-"])
    protected = [f for f in findings if f[3] == "PROTECTED"]
    open_ok = [f for f in findings if f[3] == "OPEN" and f[6]]
    open_bad = [f for f in findings if f[3] == "OPEN" and not f[6]]
    errors = [f for f in findings if f[3] in ("ERROR",)]
    print(f"  Jami endpoint: {total}  |  himoyalangan: {len(protected)}  |  ochiq: {len(open_ok) + len(open_bad)}"
          f"  |  xato: {len(errors)}")

    if open_ok:
        print("\n  Ochiq bo'lishi kutilgan (health, login, docs):")
        for f in open_ok:
            print(f"    {f[1]:<7} {f[2]}")
    if open_bad:
        print("\n  DIQQAT - autentifikatsiyasiz ochiq endpointlar:")
        for f in open_bad:
            print(f"    {f[1]:<7} {f[2]}  [{f[4] or '-'}] {f[5]}".rstrip())
    else:
        print("\n  Kutilmagan ochiq endpoint topilmadi.")
    if errors:
        print("\n  Tekshirib bo'lmaganlar:")
        for f in errors:
            print(f"    {f[1]:<7} {f[2]}  {f[5]}".rstrip())
    if open_bad:
        raise SystemExit(1)


# ============================================================================
# Servislar holati: inv server-status (UP / QISMAN / DOWN)
# ============================================================================

# Gateway orqali tekshiriladigan yo'l: konteyner ishlayapti, lekin ilova javob bermasa ham ko'rinadi
HEALTH_PATHS = {
    "gateway": "/health",
    "auth": "/auth/api/v1/common/health/",
    "core": "/core/api/v1/common/health/",
    "inspector": "/inspector/api/v1/common/health/",
    "admin": "/admin/login/",
    "monitoring": "/grafana/api/health",
}


def _compose_json(name, path, *args):
    """`docker compose ... <args>` natijasi: (ok, stdout yoki xato matni)."""
    try:
        r = subprocess.run([*_compose(name).split(), *args], cwd=path, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)
    if r.returncode:
        return False, (r.stderr.strip().splitlines() or ["javob yo'q"])[-1]
    return True, r.stdout.strip()


def _restart_policy(container):
    r = subprocess.run(["docker", "inspect", "-f", "{{.HostConfig.RestartPolicy.Name}}", container],
                       capture_output=True, text=True)
    return r.stdout.strip()


def _container_state(item):
    """Konteyner -> (ok, holat matni). Bir martalik (restart: no) va 0 bilan tugagan konteyner - ok."""
    state, health = item.get("State", ""), item.get("Health", "")
    if state == "running":
        if health in ("", "healthy"):
            return True, "ishlayapti" + (" (healthy)" if health else "")
        return False, f"ishlayapti, lekin {health}"
    if state == "exited":
        code = item.get("ExitCode", -1)
        if code == 0 and _restart_policy(item["Name"]) in ("", "no"):
            return True, "bir martalik, bajarilgan"
        return False, f"to'xtagan (exit {code})"
    return False, state or "noma'lum"


def _service_containers(name, path):
    """[(konteyner, compose servisi, ok, holat)] yoki xato matni."""
    ok, out = _compose_json(name, path, "config", "--services")
    if not ok:
        return f"compose o'qilmadi: {out}"
    declared = out.split()
    ok, out = _compose_json(name, path, "ps", "-a", "--format", "json")
    if not ok:
        return f"docker compose ps: {out}"
    items = json.loads(out) if out.startswith("[") else [json.loads(line) for line in out.splitlines() if line.strip()]
    rows, seen = [], set()
    for item in sorted(items, key=lambda x: x.get("Service", "")):
        seen.add(item.get("Service"))
        rows.append((item.get("Name", "?"), item.get("Service", "?"), *_container_state(item)))
    for svc in declared:
        if svc not in seen:
            rows.append(("-", svc, False, "yaratilmagan"))
    return rows


def _color(text, level):
    if not sys.stdout.isatty():
        return text
    code = {"UP": "32", "DOWN": "31", "QISMAN": "33"}.get(level, "0")
    return f"\033[{code}m{text}\033[0m"


# positional emas: invoke positional argumentni majburiy qiladi, `inv server-status` esa argumentsiz ishlashi kerak
@task(help={
    "target": "all (default) yoki vergul bilan: gateway,core,auth,inspector,admin,monitoring (-t core,auth)",
    "verbose": "Har bir konteynerni ko'rsatish (default: faqat muammolilari)",
})
def server_status(c, target=None, verbose=False):
    """Har bir servis holati: UP / QISMAN / DOWN (konteynerlar + gateway orqali health)"""
    if os.name == "nt":
        os.system("")  # Windows konsolida ANSI ranglarni yoqish
    base = f"http://localhost:{ENV.get('NGINX_PORT') or 80}"
    services = _resolve(target)
    results = []
    gateway_up = None

    for name, path in services:
        rows = _service_containers(name, path)
        if isinstance(rows, str):
            results.append((name, "DOWN", rows, "-", []))
            continue
        running = [r for r in rows if r[2] and r[3] != "bir martalik, bajarilgan"]
        bad = [r for r in rows if not r[2]]
        if not running:
            level = "DOWN"
        elif bad:
            level = "QISMAN"
        else:
            level = "UP"
        summary = f"{len(rows) - len(bad)}/{len(rows)} konteyner joyida"

        http = "-"
        if name == "gateway":
            gateway_up = level != "DOWN"
        if level != "DOWN" and name in HEALTH_PATHS:
            if name != "gateway" and gateway_up is False:
                http = "tekshirilmadi (gateway ishlamayapti)"
            else:
                status, _ = _probe(base + HEALTH_PATHS[name], "GET")
                http = f"{HEALTH_PATHS[name]} -> {status or 'javob yo`q'}"
                if status != 200:
                    level = "QISMAN"
                    http += "  [!]"
        results.append((name, level, summary, http, rows))

    print(f"\n  {'SERVIS':<11} {'HOLAT':<8} {'KONTEYNERLAR':<24} HTTP (gateway orqali, {base})")
    print(f"  {'-' * 11} {'-' * 8} {'-' * 24} {'-' * 40}")
    for name, level, summary, http, rows in results:
        print(f"  {name:<11} {_color(f'{level:<8}', level)} {summary:<24} {http}")
        for container, svc, ok, state in rows:
            if verbose or not ok:
                mark = "  " if ok else "!!"
                print(f"  {'':<11} {mark} {container} ({svc}): {state}")

    down = [n for n, lvl, *_ in results if lvl == "DOWN"]
    partial = [n for n, lvl, *_ in results if lvl == "QISMAN"]
    up = len(results) - len(down) - len(partial)
    print(f"\n  Jami: {len(results)} servis | UP: {up} | QISMAN: {len(partial)} | DOWN: {len(down)}")
    if down or partial:
        print("  Ishga tushirish: inv run <servis>   |   loglar: docker compose logs (servis papkasida)")
        raise SystemExit(1)


# ============================================================================
# Barcha servis repolarini shu yerdan boshqarish: inv git-status / git-pull / git-push / git-commit ...
# ============================================================================

# Commit'ga tushmasligi kerak bo'lgan fayllar (git-commit shularni ko'rsa to'xtaydi)
SECRET_PATTERNS = (
    re.compile(r"(^|/)\.env$"),
    re.compile(r"(^|/)\.env\.(?!example$)[^/]+$"),
    re.compile(r"\.(pem|key|p12|pfx)$"),
    re.compile(r"(^|/)(id_rsa|id_ed25519)$"),
    re.compile(r"(^|/)userlist\.txt$"),
)


def _git(path, *args, capture=True):
    """git -C <path> <args>. capture=False bo'lsa natija to'g'ridan-to'g'ri ekranga chiqadi."""
    r = subprocess.run(["git", "-C", str(path), *args], text=True, encoding="utf-8", errors="replace",
                       capture_output=capture)
    return r.returncode, (r.stdout or "").rstrip(), (r.stderr or "").rstrip()


def _repos(target):
    """Git repo bo'lgan servislar: [(nom, papka)]."""
    result = []
    pairs = list(_resolve(target))
    if target in (None, "", "all"):
        pairs += list(LIBRARIES.items())
    for name, path in pairs:
        if (path / ".git").exists():
            result.append((name, path))
        else:
            print(f"[!] {name}: git repo emas - o'tkazib yuborildi")
    return result


def _repo_state(path):
    """branch, upstream, ahead, behind, o'zgargan fayllar soni."""
    _, out, _ = _git(path, "status", "--porcelain=v2", "--branch")
    state = {"branch": "?", "upstream": None, "ahead": 0, "behind": 0, "changed": 0, "untracked": 0}
    for line in out.splitlines():
        if line.startswith("# branch.head "):
            state["branch"] = line.split(" ", 2)[2]
        elif line.startswith("# branch.upstream "):
            state["upstream"] = line.split(" ", 2)[2]
        elif line.startswith("# branch.ab "):
            a, b = line.split()[2:4]
            state["ahead"], state["behind"] = int(a), -int(b)
        elif line.startswith("? "):
            state["untracked"] += 1
        elif line[:2] in ("1 ", "2 ", "u "):
            state["changed"] += 1
    return state


def _target_help(extra=None):
    h = {"target": "all (default) yoki vergul bilan: gateway,core,auth,inspector,admin,monitoring"}
    h.update(extra or {})
    return h


@task(help=_target_help({"fetch": "Avval remote'dan yangilanishlarni olib, ahead/behind ni aniq ko'rsatish"}))
def git_status(c, target=None, fetch=False):
    """Barcha repolar holati: branch, ahead/behind, o'zgarishlar, oxirgi commit"""
    repos = _repos(target)
    if fetch:
        for name, path in repos:
            code, _, err = _git(path, "fetch", "--prune", "--quiet")
            if code:
                print(f"[!] {name}: fetch xato - {err.splitlines()[-1] if err else ''}")
    print(f"\n  {'SERVIS':<11} {'BRANCH':<16} {'REMOTE':<12} {'LOKAL':<14} OXIRGI COMMIT")
    print(f"  {'-' * 11} {'-' * 16} {'-' * 12} {'-' * 14} {'-' * 40}")
    for name, path in repos:
        s = _repo_state(path)
        if not s["upstream"]:
            remote = "upstream yo'q"
        elif s["ahead"] or s["behind"]:
            remote = " ".join(x for x in (f"+{s['ahead']} push" if s["ahead"] else "",
                                          f"-{s['behind']} pull" if s["behind"] else "") if x)
        else:
            remote = "sinxron"
        local = []
        if s["changed"]:
            local.append(f"{s['changed']} o'zg.")
        if s["untracked"]:
            local.append(f"{s['untracked']} yangi")
        _, last, _ = _git(path, "log", "-1", "--format=%h %s (%cr)")
        print(f"  {name:<11} {s['branch'][:16]:<16} {remote:<12} {', '.join(local) or 'toza':<14} {last[:60]}")
    if not fetch:
        print("\n  (remote holatini yangilash uchun: inv git-status --fetch)")


@task(help=_target_help())
def git_fetch(c, target=None):
    """Barcha repolarda git fetch --prune"""
    for name, path in _repos(target):
        code, _, err = _git(path, "fetch", "--prune")
        print(f"  {name:<11} {'OK' if code == 0 else 'XATO: ' + (err.splitlines()[-1] if err else '')}")


@task(help=_target_help())
def git_pull(c, target=None):
    """Barcha repolarda git pull --ff-only (o'zgarishi bor yoki ajralib ketgan repolar o'tkazib yuboriladi)"""
    for name, path in _repos(target):
        s = _repo_state(path)
        if s["changed"]:
            print(f"  {name:<11} O'TKAZILDI: commit qilinmagan o'zgarishlar bor ({s['changed']} ta)")
            continue
        if not s["upstream"]:
            print(f"  {name:<11} O'TKAZILDI: upstream branch yo'q")
            continue
        code, out, err = _git(path, "pull", "--ff-only")
        if code:
            msg = (err or out).splitlines()[-1] if (err or out) else ""
            print(f"  {name:<11} XATO: {msg}  (merge/rebase'ni qo'lda qiling)")
        else:
            print(f"  {name:<11} {out.splitlines()[0] if out else 'OK'}")


@task(help=_target_help())
def git_push(c, target=None):
    """Push qilinmagan commit'i bor repolarni push qiladi"""
    pushed = 0
    for name, path in _repos(target):
        s = _repo_state(path)
        if not s["upstream"]:
            code, _, err = _git(path, "push", "-u", "origin", s["branch"])
        elif s["ahead"]:
            if s["behind"]:
                print(f"  {name:<11} O'TKAZILDI: remote'da yangi commit'lar bor ({s['behind']} ta), avval inv git-pull")
                continue
            code, _, err = _git(path, "push")
        else:
            continue
        pushed += 1
        print(f"  {name:<11} {'push qilindi' if code == 0 else 'XATO: ' + (err.splitlines()[-1] if err else '')}")
    if not pushed:
        print("  Push qilinadigan commit yo'q.")


@task(help=_target_help({
    "message": "Commit xabari (majburiy)",
    "push": "Commit'dan keyin push ham qilish",
    "dry": "Faqat nima commit bo'lishini ko'rsatish",
}))
def git_commit(c, message, target=None, push=False, dry=False):
    """O'zgarishi bor repolarda: git add -A + commit (maxfiy fayllar tekshiriladi)"""
    committed = []
    for name, path in _repos(target):
        _, out, _ = _git(path, "status", "--porcelain", "--untracked-files=all")
        files = [line[3:].strip().strip('"') for line in out.splitlines() if line.strip()]
        if not files:
            continue
        secrets = [f for f in files if any(rx.search(f.split(" -> ")[-1]) for rx in SECRET_PATTERNS)]
        print(f"\n  == {name} ({len(files)} ta fayl)")
        for line in out.splitlines()[:15]:
            print(f"     {line}")
        if len(files) > 15:
            print(f"     ... yana {len(files) - 15} ta")
        if secrets:
            print(f"  [!] TO'XTATILDI: maxfiy fayllar commit'ga tushmoqchi: {', '.join(secrets)}")
            print("      .gitignore ga qo'shing yoki: git -C <repo> rm --cached <fayl>")
            continue
        if dry:
            continue
        _git(path, "add", "-A")
        code, out, err = _git(path, "commit", "-m", message)
        if code:
            print(f"  XATO: {(err or out).splitlines()[-1]}")
            continue
        print(f"  commit: {out.splitlines()[0]}")
        committed.append(name)
    if not committed and not dry:
        print("\n  Commit qilinadigan o'zgarish yo'q.")
    if push and committed:
        print()
        git_push(c, ",".join(committed))


@task(help=_target_help({"stat": "Fayllar bo'yicha qisqa statistika (default) yoki to'liq diff (--no-stat)"}))
def git_diff(c, target=None, stat=True):
    """Commit qilinmagan o'zgarishlar"""
    for name, path in _repos(target):
        _, out, _ = _git(path, "status", "--short")
        if not out:
            continue
        _banner(name)
        print(out)
        if not stat:
            _git(path, "--no-pager", "diff", capture=False)


@task(help=_target_help({"n": "Har bir repodan nechta commit (default 5)"}))
def git_log(c, target=None, n=5):
    """Har bir reponing oxirgi commit'lari"""
    for name, path in _repos(target):
        _, out, _ = _git(path, "log", f"-{n}", "--format=%h  %<(12,trunc)%cr  %<(14,trunc)%an  %s")
        print(f"\n  == {name}")
        print("\n".join("     " + l for l in out.splitlines()) or "     (commit yo'q)")


@task(help=_target_help({
    "name": "Branch nomi",
    "create": "Yangi branch yaratish (-b)",
}))
def git_branch(c, name, target=None, create=False):
    """Barcha repolarda branch'ga o'tish (yoki --create bilan yangisini ochish)"""
    for svc, path in _repos(target):
        if _repo_state(path)["changed"]:
            print(f"  {svc:<11} O'TKAZILDI: commit qilinmagan o'zgarishlar bor")
            continue
        args = ["switch", "-c", name] if create else ["switch", name]
        code, out, err = _git(path, *args)
        print(f"  {svc:<11} {'OK' if code == 0 else 'XATO: ' + ((err or out).splitlines()[-1])}")


@task(help=_target_help({"cmd": "Istalgan git buyrug'i, masalan: \"stash list\" yoki \"remote -v\""}))
def git_run(c, cmd, target=None):
    """Istalgan git buyrug'ini hamma repoda bajarish: inv git-run "remote -v" """
    import shlex
    for name, path in _repos(target):
        print(f"\n  == {name}", flush=True)
        _git(path, *shlex.split(cmd), capture=False)


# ============================================================================
# Testlar
# ============================================================================

@task(help={"k": "pytest -k filtri", "verbose": "Har bir testni ko'rsatish"})
def e2e(c, k=None, verbose=False):
    """Gateway orqali servislararo smoke testlar (auth -> core / inspector). Hamma servis ishlab turishi kerak"""
    args = ["-v" if verbose else "-q", "-p", "no:cacheprovider"]
    if k:
        args += ["-k", f'"{k}"']
    c.run(f"python -m pytest {BASE_DIR / 'tests'} {' '.join(args)}", pty=PTY)


@task(help={"target": "all (default) yoki vergul bilan: core,auth,inspector"})
def test(c, target=None):
    """Har bir servisning o'z testlari (tests/ papkasi bor bo'lsa) (umumiy kod testlari ham shu yerda: tests/test_common_*.py)"""
    everything = {**SERVICES, **LIBRARIES}
    if target in (None, "", "all"):
        repos = everything
    else:
        names = [n.strip() for n in target.split(",") if n.strip()]
        unknown = [n for n in names if n not in everything]
        if unknown:
            raise SystemExit(f"Noma'lum: {', '.join(unknown)}. Mavjud: all, {', '.join(everything)}")
        repos = {n: everything[n] for n in names}

    failed = []
    for name, path in repos.items():
        # gateway testlari - e2e (inv e2e)
        if name == "gateway" or not (path / "tests").is_dir():
            continue
        _banner(f"{name}: pytest")
        with c.cd(str(path)):
            if c.run("python -m pytest tests -q -p no:cacheprovider", pty=PTY, warn=True).failed:
                failed.append(name)
    print("\nNatija:", "hammasi o'tdi" if not failed else f"xato: {', '.join(failed)}")
