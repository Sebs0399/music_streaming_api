from django.contrib import admin
from django.urls import include, path

from streamers.middleware import json_not_found_handler, json_server_error_handler

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("streamers.urls")),
]

handler404 = json_not_found_handler
handler500 = json_server_error_handler

