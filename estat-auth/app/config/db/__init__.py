from estat_common.db import *
from estat_common.db import db_helper

from config.settings import DB_SETTINGS

# auth Postgres'ga to'g'ridan-to'g'ri ulanadi (pgbouncer yo'q)
db_helper.configure(DB_SETTINGS.URL, echo=DB_SETTINGS.ECHO)
