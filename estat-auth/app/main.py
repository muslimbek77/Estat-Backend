from fastapi import FastAPI, Request

from config import APP_SETTINGS
from config.server import Server


def app(_=None) -> FastAPI:
    main = FastAPI(
        title=APP_SETTINGS.PROJECT_NAME,
        debug=APP_SETTINGS.DEBUG,
        version=APP_SETTINGS.VERSION,
        swagger_ui_parameters={
            "defaultModelsExpandDepth": -1,
        },
        lifespan=Server.lifespan,
        docs_url='/docs' if APP_SETTINGS.SHOW_DOCS else None,
        redoc_url='/redoc' if APP_SETTINGS.SHOW_DOCS else None,
        openapi_url='/openapi.json' if APP_SETTINGS.SHOW_DOCS else None,
    )

    @main.get('/', include_in_schema=False)
    def index(request: Request):
        if APP_SETTINGS.SHOW_DOCS:
            return {'docs': f'{request.url}docs'}
        return {'status': 'ok'}

    return Server(main).get_app()
