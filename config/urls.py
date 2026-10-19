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
from django.http import FileResponse
from django.urls import path, include
from django.views.static import serve


def home(request):
    file_path = Path(settings.BASE_DIR) / "ReVisit" / "index.html"
    return FileResponse(open(file_path, "rb"), content_type="text/html")


urlpatterns = [
    path("", home, name="home"),
    path("admin/", admin.site.urls),
    path("api/", include("organizer.urls")),

    path("css/<path:path>", serve, {
        "document_root": Path(settings.BASE_DIR) / "ReVisit" / "css"
    }),
    path("js/<path:path>", serve, {
        "document_root": Path(settings.BASE_DIR) / "ReVisit" / "js"
    }),
]

if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT,
    )