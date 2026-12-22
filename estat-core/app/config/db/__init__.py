from estat_common.db import *
from estat_common.db import db_helper

from config.settings import DB_SETTINGS

# Ilova pgbouncer (transaction mode) orqali ulanadi: prepared statement keshi o'chiriladi, pool pgbouncer'da
db_helper.configure(DB_SETTINGS.URL, echo=DB_SETTINGS.ECHO, pgbouncer=DB_SETTINGS.DB_PGBOUNCER)
