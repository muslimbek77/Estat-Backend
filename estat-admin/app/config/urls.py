from django.contrib import admin
from django.urls import path

from .views import health

admin.site.site_header = 'E-Stat Admin'
admin.site.site_title = 'E-Stat Admin'

urlpatterns = [
    path('admin/', admin.site.urls),
    path('health/', health),
]
