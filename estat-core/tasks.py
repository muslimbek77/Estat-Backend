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


@task
def protoc(c):
    """apps/*/protos/*.proto dan Python kodini (pb2, pb2_grpc, .pyi) generatsiya qiladi."""
    import grpc_tools

    protos = sorted(p.relative_to(APP_DIR).as_posix() for p in APP_DIR.glob("apps/*/protos/*.proto"))
    if not protos:
        raise SystemExit("proto fayllar topilmadi")

    well_known = Path(grpc_tools.__file__).parent / "_proto"
    with c.cd(str(APP_DIR)):
        c.run(
            f'python -m grpc_tools.protoc -I . -I "{well_known}" '
            f'--python_out=. --grpc_python_out=. --mypy_out=. --mypy_grpc_out=. {" ".join(protos)}'
        )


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
