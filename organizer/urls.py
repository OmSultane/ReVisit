from rest_framework.routers import DefaultRouter
from django.urls import path

from .views import (
    CategoryViewSet,
    TagViewSet,
    ContentViewSet,
    UserProfileViewSet,
    dashboard,
    register,
    user_login,
    user_logout,
    user_profile_view,
    change_password,
)

router = DefaultRouter()

router.register('categories', CategoryViewSet)
router.register('tags', TagViewSet)
router.register('content', ContentViewSet)
router.register('profile', UserProfileViewSet)

urlpatterns = [
    path('profile/', user_profile_view, name='user-profile'),
    path('dashboard/', dashboard, name='dashboard'),

    # Existing authentication URLs
    path('auth/register/', register, name='register'),
    path('auth/login/', user_login, name='login'),
    path('auth/logout/', user_logout, name='logout'),
    path('auth/change-password/', change_password, name='change-password'),

    # URL aliases
    path('register/', register, name='register-alias'),
    path('login/', user_login, name='login-alias'),
    path('logout/', user_logout, name='logout-alias'),
    path('change-password/', change_password, name='change-password-alias'),
]

urlpatterns += router.urls