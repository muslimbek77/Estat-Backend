from pathlib import Path

from invoke import task

APP_DIR = Path(__file__).resolve().parent / "app"


@task(help={"app": "App nomi (masalan: common)", "message": "Migratsiya izohi"})
def makemigrations(c, app, message="auto"):
    migrations_dir = APP_DIR / "apps" / app / "migrations"
    if not migrations_dir.is_dir():
        raise SystemExit(f"'{migrations_dir}' topilmadi")

    has_revisions = any(p.name != "__init__.py" for p in migrations_dir.glob("*.py"))
    if has_revisions:
        head_args = f"--head={app}@head"
    else:
        head_args = f"--head=base --branch-label={app} --version-path=apps/{app}/migrations"

    with c.cd(str(APP_DIR)):
        c.run(f'alembic -x app={app} revision --autogenerate -m "{message}" {head_args}')


PROTOS_DIR = APP_DIR.parent.parent / "estat-protos"


@task
def protoc(c):
    """../estat-protos dagi barcha .proto dan Python kodini app/estat_protos/ ga generatsiya qiladi."""
    import grpc_tools

    protos = sorted(p.relative_to(PROTOS_DIR).as_posix() for p in PROTOS_DIR.glob("estat_protos/**/*.proto"))
    if not protos:
        raise SystemExit(f"{PROTOS_DIR} da proto fayllar topilmadi")

    well_known = Path(grpc_tools.__file__).parent / "_proto"
    c.run(
        f'python -m grpc_tools.protoc -I "{PROTOS_DIR}" -I "{well_known}" '
        f'--python_out="{APP_DIR}" --grpc_python_out="{APP_DIR}" --mypy_out="{APP_DIR}" --mypy_grpc_out="{APP_DIR}" '
        f'{" ".join(protos)}'
    )


@task
def jwt_keys(c):
    """Yangi Ed25519 kalit juftligi: private -> estat-auth/.env, public -> core va inspector .env."""
    from estat_common.jwt import generate_keypair

    private, public = generate_keypair()
    def one_line(pem: str) -> str:
        # .env da bir qatorda: haqiqiy qator oxirlari `\n` matniga almashtiriladi
        return pem.strip().replace("\n", "\\n")

    print("# estat-auth/.env")
    print(f'JWT_PRIVATE_KEY="{one_line(private)}"')
    print()
    print("# estat-core/.env va estat-inspector-service/.env")
    print(f'JWT_PUBLIC_KEY="{one_line(public)}"')


@task
def migrate(c):
    with c.cd(str(APP_DIR)):
        c.run("alembic upgrade heads")


@task(iterable=["file"])
def logs(c, file):
    files = file or ["gunicorn_error", "gunicorn_access"]
    paths = " ".join(f"app/logs/{f}.log" for f in files)
    c.run(f"tail -f {paths}", pty=True)


@task
def logs_grpc(c):
    files = ["grpc_error", "grpc_access"]
    paths = " ".join(f"app/logs/{f}.log" for f in files)
    c.run(f"tail -f {paths}", pty=True)
