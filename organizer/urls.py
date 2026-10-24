from rest_framework.routers import DefaultRouter
from django.urls import path

from .views import (
    CategoryViewSet,
    TagViewSet,
    ContentViewSet,
    UserProfileViewSet,
    TaskViewSet,
    dashboard,
    register,
    user_login,
    user_logout,
    user_profile_view,
    change_password,
    get_or_create_session,
    get_current_user,
    csrf_token_view,
)

router = DefaultRouter()

router.register('categories', CategoryViewSet)
router.register('tags', TagViewSet)
router.register('content', ContentViewSet)
router.register('profile', UserProfileViewSet)
router.register('tasks', TaskViewSet)

urlpatterns = [
    path('profile/', user_profile_view, name='user-profile'),
    path('dashboard/', dashboard, name='dashboard'),

    # Session & CSRF endpoints
    path('auth/csrf/', csrf_token_view, name='auth-csrf'),
    path('auth/session/', get_or_create_session, name='auth-session'),
    path('session/', get_or_create_session, name='session-alias'),

    # Authentication endpoints
    path('auth/me/', get_current_user, name='auth-me'),
    path('auth/signup/', register, name='auth-signup'),
    path('auth/register/', register, name='auth-register'),
    path('auth/login/', user_login, name='auth-login'),
    path('auth/logout/', user_logout, name='auth-logout'),
    path('auth/change-password/', change_password, name='auth-change-password'),

    # URL aliases
    path('signup/', register, name='signup-alias'),
    path('register/', register, name='register-alias'),
    path('login/', user_login, name='login-alias'),
    path('logout/', user_logout, name='logout-alias'),
    path('me/', get_current_user, name='me-alias'),
    path('change-password/', change_password, name='change-password-alias'),
]

urlpatterns += router.urls