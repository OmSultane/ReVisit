"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from pathlib import Path

from django.contrib import admin
from django.conf import settings
from django.conf.urls.static import static
from django.http import FileResponse, Http404
from django.urls import path, include
from django.views.static import serve


def get_frontend_file():
    candidates = [
        Path(settings.BASE_DIR) / "index.html",
        Path(settings.BASE_DIR) / "ReVisit" / "index.html",
        Path(settings.BASE_DIR) / "frontend" / "index.html",
    ]
    for p in candidates:
        if p.is_file():
            return p
    return None


def get_asset_dir(folder_name):
    candidates = [
        Path(settings.BASE_DIR) / folder_name,
        Path(settings.BASE_DIR) / "ReVisit" / folder_name,
        Path(settings.BASE_DIR) / "frontend" / folder_name,
    ]
    for p in candidates:
        if p.is_dir():
            return p
    return Path(settings.BASE_DIR) / folder_name


def home(request):
    file_path = get_frontend_file()
    if not file_path:
        raise Http404("Frontend index.html was not found.")
    return FileResponse(open(file_path, "rb"), content_type="text/html")


urlpatterns = [
    path("", home, name="home"),
    path("admin/", admin.site.urls),
    path("api/", include("organizer.urls")),

    path("css/<path:path>", serve, {
        "document_root": get_asset_dir("css")
    }),
    path("js/<path:path>", serve, {
        "document_root": get_asset_dir("js")
    }),
]

if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT,
    )