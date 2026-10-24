from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.db.models import Q, F, Case, When, Value, IntegerField
from django.utils import timezone
from django.http import FileResponse
from django.middleware.csrf import get_token

from rest_framework import viewsets, filters, status
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.decorators import api_view, permission_classes, action
from rest_framework.response import Response
from rest_framework.authtoken.models import Token

from .models import UserProfile, Category, Tag, Content, Task
from .serializers import (
    UserProfileSerializer,
    CategorySerializer,
    TagSerializer,
    ContentSerializer,
    RegisterSerializer,
    TaskSerializer
)


DEFAULT_STARTER_CATEGORIES = [
    {
        'name': 'Coding',
        'icon': 'code',
        'accent_class': 'cat-coding',
        'description': 'Code snippets, tutorials, backend frameworks, and scripts'
    },
    {
        'name': 'Study',
        'icon': 'book-open',
        'accent_class': 'cat-study',
        'description': 'Academic coursework, DSA sheets, exam notes, and guides'
    },
    {
        'name': 'Career',
        'icon': 'briefcase',
        'accent_class': 'cat-career',
        'description': 'Resumes, interview preparation, system design, and job leads'
    },
    {
        'name': 'Projects',
        'icon': 'folder-git',
        'accent_class': 'cat-projects',
        'description': 'Project documentation, architecture diagrams, and task notes'
    },
    {
        'name': 'Design',
        'icon': 'palette',
        'accent_class': 'cat-design',
        'description': 'UI/UX inspiration, style guides, and design assets'
    },
    {
        'name': 'Personal',
        'icon': 'user',
        'accent_class': 'cat-personal',
        'description': 'Personal goals, reading lists, journals, and bookmarks'
    }
]


def ensure_starter_categories(user):
    """Seed default starter categories for user if user has none."""
    if not user or not user.is_authenticated:
        return
    if not Category.objects.filter(user=user).exists():
        for cat in DEFAULT_STARTER_CATEGORIES:
            Category.objects.get_or_create(
                user=user,
                name=cat['name'],
                defaults={
                    'icon': cat['icon'],
                    'accent_class': cat['accent_class'],
                    'description': cat['description']
                }
            )


class CategoryViewSet(viewsets.ModelViewSet):

    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        if self.request.user.is_authenticated:
            ensure_starter_categories(self.request.user)
            return Category.objects.filter(user=self.request.user)
        return Category.objects.none()

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class TagViewSet(viewsets.ModelViewSet):

    queryset = Tag.objects.all()
    serializer_class = TagSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Tag.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class ContentViewSet(viewsets.ModelViewSet):

    queryset = Content.objects.all()
    serializer_class = ContentSerializer
    permission_classes = [IsAuthenticated]

    filter_backends = [filters.SearchFilter]
    search_fields = [
        'title',
        'description',
        'note_body',
        'why_saved',
        'platform',
        'resource_type'
    ]

    def get_queryset(self):
        queryset = Content.objects.filter(
            user=self.request.user
        )

        # Search parameter (support both ?search= and ?q=)
        search_query = self.request.query_params.get('search') or self.request.query_params.get('q')
        if search_query:
            q = search_query.strip()
            queryset = queryset.filter(
                Q(title__icontains=q) |
                Q(description__icontains=q) |
                Q(note_body__icontains=q) |
                Q(why_saved__icontains=q) |
                Q(platform__icontains=q) |
                Q(resource_type__icontains=q) |
                Q(tags__name__icontains=q)
            ).distinct()

        # Favorite filter (support both is_favorite and favorite)
        is_fav = self.request.query_params.get('is_favorite') or self.request.query_params.get('favorite')
        if is_fav in ['true', '1', 'True']:
            queryset = queryset.filter(is_favorite=True)
        elif is_fav in ['false', '0', 'False']:
            queryset = queryset.filter(is_favorite=False)

        # Content type filter
        content_type = self.request.query_params.get('type') or self.request.query_params.get('content_type')
        if content_type and content_type.lower() != 'all':
            queryset = queryset.filter(content_type=content_type.lower())

        # Storage type filter
        storage_type = self.request.query_params.get('storage_type')
        if storage_type and storage_type.lower() != 'all':
            queryset = queryset.filter(storage_type=storage_type.lower())

        # Category filter (by id or slug or name)
        category = self.request.query_params.get('category')
        if category and category.lower() != 'all':
            if category.isdigit():
                queryset = queryset.filter(category_id=int(category))
            else:
                queryset = queryset.filter(
                    Q(category__slug__iexact=category) |
                    Q(category__name__iexact=category)
                )

        # Tag filter
        tag = self.request.query_params.get('tag')
        if tag:
            queryset = queryset.filter(tags__name__iexact=tag.strip())

        # Revisit status filter
        revisit_status = self.request.query_params.get('revisit_status')
        if revisit_status and revisit_status.lower() != 'all':
            queryset = queryset.filter(revisit_status=revisit_status)

        # Sorting
        sort = self.request.query_params.get('sort', 'recent')
        if sort in ['oldest', 'date-asc']:
            queryset = queryset.order_by('created_at')
        elif sort in ['title', 'alpha-asc', 'a-z']:
            queryset = queryset.order_by('title')
        elif sort in ['alpha-desc', 'z-a']:
            queryset = queryset.order_by('-title')
        else:
            queryset = queryset.order_by('-created_at')

        return queryset

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(detail=True, methods=['get'], url_path='file')
    def view_file(self, request, pk=None):
        """
        Secure inline file streaming for images, videos, and documents:
        - Scoped strictly to request.user
        - Supports video seeking via Accept-Ranges: bytes header
        - Content-Disposition: inline allows in-browser rendering
        """
        content = self.get_object()

        if not content.file:
            return Response(
                {'error': 'No file is attached to this content.'},
                status=status.HTTP_404_NOT_FOUND
            )

        try:
            import mimetypes
            content_type = content.file_type or mimetypes.guess_type(content.file.name)[0] or 'application/octet-stream'
            filename = content.file_name or os.path.basename(content.file.name)
            file_size = content.file.size

            range_header = request.headers.get('Range') or request.META.get('HTTP_RANGE')
            if range_header and range_header.startswith('bytes='):
                ranges = range_header[6:].split('-')
                start = int(ranges[0]) if ranges[0] else 0
                end = int(ranges[1]) if (len(ranges) > 1 and ranges[1]) else file_size - 1
                start = max(0, min(start, file_size - 1))
                end = max(start, min(end, file_size - 1))
                length = end - start + 1

                f = content.file.open('rb')
                f.seek(start)
                data = f.read(length)
                f.close()

                from django.http import HttpResponse
                response = HttpResponse(data, status=206, content_type=content_type)
                response['Content-Range'] = f'bytes {start}-{end}/{file_size}'
                response['Content-Length'] = str(length)
                response['Accept-Ranges'] = 'bytes'
                response['Content-Disposition'] = f'inline; filename="{filename}"'
                return response

            response = FileResponse(
                content.file.open('rb'),
                content_type=content_type
            )
            response['Accept-Ranges'] = 'bytes'
            response['Content-Disposition'] = f'inline; filename="{filename}"'
            return response
        except (FileNotFoundError, ValueError):
            return Response(
                {'error': 'File not found on storage.'},
                status=status.HTTP_404_NOT_FOUND
            )

    @action(detail=True, methods=['get'], url_path='download')
    def download(self, request, pk=None):
        """
        Secure file download attachment:
        - Scoped strictly to request.user
        - Forces browser download with Content-Disposition: attachment
        """
        content = self.get_object()

        if not content.file:
            return Response(
                {'error': 'No file is attached to this content.'},
                status=status.HTTP_404_NOT_FOUND
            )

        try:
            import mimetypes
            content_type = content.file_type or mimetypes.guess_type(content.file.name)[0] or 'application/octet-stream'
            response = FileResponse(
                content.file.open('rb'),
                as_attachment=True,
                filename=content.file_name or os.path.basename(content.file.name),
                content_type=content_type
            )
            return response
        except (FileNotFoundError, ValueError):
            return Response(
                {'error': 'File not found on storage.'},
                status=status.HTTP_404_NOT_FOUND
            )

    @action(detail=True, methods=['post'], url_path='toggle-favorite')
    def toggle_favorite(self, request, pk=None):
        content = self.get_object()
        content.is_favorite = not content.is_favorite
        content.save(update_fields=['is_favorite'])
        return Response({
            'id': content.id,
            'is_favorite': content.is_favorite,
            'message': f"Item {'added to' if content.is_favorite else 'removed from'} favorites"
        })

    @action(detail=True, methods=['post'], url_path='toggle-fav')
    def toggle_fav(self, request, pk=None):
        return self.toggle_favorite(request, pk)

    @action(detail=True, methods=['patch'], url_path='status')
    def update_status(self, request, pk=None):
        content = self.get_object()
        new_status = request.data.get('revisit_status')
        if new_status in dict(Content.REVISIT_STATUSES):
            content.revisit_status = new_status
            content.save(update_fields=['revisit_status'])
            return Response(self.get_serializer(content).data)
        return Response(
            {'error': 'Invalid revisit status'},
            status=status.HTTP_400_BAD_REQUEST
        )

    @action(detail=False, methods=['post'], url_path='clear-all')
    def clear_all(self, request):
        items = Content.objects.filter(user=request.user)
        count = items.count()
        for item in items:
            item.delete()
        return Response({
            'message': f'Successfully cleared {count} items'
        })

    @action(detail=False, methods=['get'], url_path='export')
    def export_data(self, request):
        items = Content.objects.filter(user=request.user)
        categories = Category.objects.filter(user=request.user)
        return Response({
            'export_date': timezone.now().isoformat(),
            'version': '1.0.0',
            'categories': CategorySerializer(categories, many=True).data,
            'items': ContentSerializer(
                items,
                many=True,
                context={'request': request}
            ).data
        })


class UserProfileViewSet(viewsets.ModelViewSet):

    queryset = UserProfile.objects.all()
    serializer_class = UserProfileSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return UserProfile.objects.filter(
            user=self.request.user
        )

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class TaskViewSet(viewsets.ModelViewSet):
    queryset = Task.objects.all()
    serializer_class = TaskSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [filters.SearchFilter]
    search_fields = ['title', 'description']

    def get_queryset(self):
        queryset = Task.objects.filter(user=self.request.user)

        # Search parameter (?search= or ?q=)
        search_query = self.request.query_params.get('search') or self.request.query_params.get('q')
        if search_query:
            q = search_query.strip()
            queryset = queryset.filter(
                Q(title__icontains=q) | Q(description__icontains=q)
            )

        # Status filter (?status=completed | pending | all or ?is_completed=true | false)
        status_param = self.request.query_params.get('status')
        if status_param:
            status_lower = status_param.strip().lower()
            if status_lower in ['completed', 'done']:
                queryset = queryset.filter(is_completed=True)
            elif status_lower in ['pending', 'active', 'todo']:
                queryset = queryset.filter(is_completed=False)

        is_completed_param = self.request.query_params.get('is_completed')
        if is_completed_param is not None:
            if str(is_completed_param).lower() in ['true', '1']:
                queryset = queryset.filter(is_completed=True)
            elif str(is_completed_param).lower() in ['false', '0']:
                queryset = queryset.filter(is_completed=False)

        # Priority filter (?priority=low | medium | high)
        priority_param = self.request.query_params.get('priority')
        if priority_param and priority_param.lower() != 'all':
            queryset = queryset.filter(priority=priority_param.lower())

        # Sorting (?sort= or ?ordering=)
        sort_param = self.request.query_params.get('sort') or self.request.query_params.get('ordering')
        if sort_param:
            sort_lower = sort_param.lower().strip()
            if sort_lower in ['due_date', 'duedate', 'due-date']:
                queryset = queryset.order_by(F('due_date').asc(nulls_last=True), '-created_at')
            elif sort_lower in ['-due_date', '-duedate']:
                queryset = queryset.order_by(F('due_date').desc(nulls_last=True), '-created_at')
            elif sort_lower in ['priority', 'priority-desc']:
                priority_order = Case(
                    When(priority='high', then=Value(1)),
                    When(priority='medium', then=Value(2)),
                    When(priority='low', then=Value(3)),
                    default=Value(4),
                    output_field=IntegerField()
                )
                queryset = queryset.order_by(priority_order, F('due_date').asc(nulls_last=True), '-created_at')
            elif sort_lower in ['priority-asc']:
                priority_order = Case(
                    When(priority='low', then=Value(1)),
                    When(priority='medium', then=Value(2)),
                    When(priority='high', then=Value(3)),
                    default=Value(4),
                    output_field=IntegerField()
                )
                queryset = queryset.order_by(priority_order, '-created_at')
            elif sort_lower in ['oldest', 'created_at']:
                queryset = queryset.order_by('created_at')
            elif sort_lower in ['title', 'a-z']:
                queryset = queryset.order_by('title')
            else:
                queryset = queryset.order_by('-created_at')
        else:
            queryset = queryset.order_by('-created_at')

        return queryset

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(detail=True, methods=['post', 'patch'], url_path='toggle-complete')
    def toggle_complete(self, request, pk=None):
        task = self.get_object()
        task.is_completed = not task.is_completed
        task.save(update_fields=['is_completed', 'updated_at'])
        serializer = self.get_serializer(task)
        return Response(serializer.data)

    @action(detail=False, methods=['get'], url_path='stats')
    def stats(self, request):
        user_tasks = Task.objects.filter(user=request.user)
        today = timezone.now().date()
        return Response({
            'total': user_tasks.count(),
            'pending': user_tasks.filter(is_completed=False).count(),
            'completed': user_tasks.filter(is_completed=True).count(),
            'high_priority': user_tasks.filter(priority='high', is_completed=False).count(),
            'overdue': user_tasks.filter(is_completed=False, due_date__lt=today).count(),
        })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def dashboard(request):

    ensure_starter_categories(request.user)

    contents = Content.objects.filter(
        user=request.user
    )

    categories = Category.objects.filter(
        user=request.user
    )

    user_tasks = Task.objects.filter(
        user=request.user
    )

    tasks_stats = {
        'total': user_tasks.count(),
        'pending': user_tasks.filter(is_completed=False).count(),
        'completed': user_tasks.filter(is_completed=True).count(),
        'high_priority': user_tasks.filter(priority='high', is_completed=False).count(),
        'overdue': user_tasks.filter(is_completed=False, due_date__lt=timezone.now().date()).count(),
    }

    upcoming_tasks = user_tasks.filter(is_completed=False).order_by(
        F('due_date').asc(nulls_last=True),
        '-created_at'
    )[:5]

    stats = {
        'total': contents.count(),
        'total_content': contents.count(),
        'stored': contents.filter(storage_type='stored').count(),
        'external': contents.filter(storage_type='external').count(),
        'documents': contents.filter(
            content_type='document'
        ).count(),
        'images': contents.filter(
            content_type='image'
        ).count(),
        'videos': contents.filter(
            content_type='video'
        ).count(),
        'notes': contents.filter(
            content_type='note'
        ).count(),
        'links': contents.filter(
            content_type='link'
        ).count(),
        'favorites': contents.filter(
            is_favorite=True
        ).count(),
        'categories': categories.count(),
        'categories_count': categories.count(),
        'tasks_total': tasks_stats['total'],
        'tasks_pending': tasks_stats['pending'],
        'tasks_completed': tasks_stats['completed'],
    }

    recent_items = contents.order_by('-created_at')[:6]

    data = {
        **stats,
        'stats': stats,
        'tasks_stats': tasks_stats,
        'tasks': tasks_stats,
        'upcoming_tasks': TaskSerializer(
            upcoming_tasks,
            many=True,
            context={'request': request}
        ).data,
        'categories': CategorySerializer(
            categories,
            many=True
        ).data,
        'recent_items': ContentSerializer(
            recent_items,
            many=True,
            context={'request': request}
        ).data,
    }

    return Response(data)


def get_user_response_data(user, token=None):
    if not token:
        token, _ = Token.objects.get_or_create(user=user)
    
    profile, _ = UserProfile.objects.get_or_create(
        user=user,
        defaults={
            'avatar_initial': (user.first_name or user.username)[0].upper() if (user.first_name or user.username) else 'U',
            'bio': f"DigitalVault workspace for {user.get_full_name() or user.username}."
        }
    )
    
    full_name = f"{user.first_name} {user.last_name}".strip() or user.username

    return {
        'id': user.id,
        'username': user.username,
        'email': user.email,
        'first_name': user.first_name,
        'last_name': user.last_name,
        'name': full_name,
        'bio': profile.bio,
        'avatar_initial': profile.avatar_initial or (full_name[0].upper() if full_name else 'U'),
        'theme': profile.theme,
        'view_density': profile.view_density,
        'default_sort': profile.default_sort,
        'show_recent_dashboard': profile.show_recent_dashboard,
        'show_favorites_dashboard': profile.show_favorites_dashboard,
        'token': token.key,
    }


@api_view(['GET', 'POST'])
@permission_classes([AllowAny])
def get_or_create_session(request):
    """
    Check or establish user session.
    If credentials provided, authenticate and log in.
    If authenticated via session or token, return current user profile.
    If unauthenticated, return HTTP 401 (do not automatically log into a default account).
    """
    username = request.data.get('username') or request.query_params.get('username')
    password = request.data.get('password') or request.query_params.get('password')

    if username and password:
        user = authenticate(
            request=request._request if hasattr(request, '_request') else request,
            username=username,
            password=password
        )
        if not user:
            return Response({'error': 'Invalid credentials'}, status=status.HTTP_401_UNAUTHORIZED)
        login(request._request if hasattr(request, '_request') else request, user)
    elif request.user and request.user.is_authenticated:
        user = request.user
    else:
        return Response(
            {'authenticated': False, 'error': 'No active authenticated session.'},
            status=status.HTTP_401_UNAUTHORIZED
        )

    ensure_starter_categories(user)
    token, _ = Token.objects.get_or_create(user=user)
    return Response(get_user_response_data(user, token))


@api_view(['GET'])
@permission_classes([AllowAny])
def get_current_user(request):
    """
    Return currently authenticated user information.
    Returns 401 if not authenticated.
    """
    if request.user and request.user.is_authenticated:
        ensure_starter_categories(request.user)
        token, _ = Token.objects.get_or_create(user=request.user)
        user_data = get_user_response_data(request.user, token)
        return Response({
            'authenticated': True,
            'user': user_data,
            **user_data
        })

    return Response(
        {'authenticated': False, 'error': 'Not authenticated.'},
        status=status.HTTP_401_UNAUTHORIZED
    )


@api_view(['GET'])
@permission_classes([AllowAny])
def csrf_token_view(request):
    """Return CSRF token and set csrftoken cookie."""
    token = get_token(request._request if hasattr(request, '_request') else request)
    return Response({'csrfToken': token})


@api_view(['GET', 'PATCH', 'PUT'])
@permission_classes([IsAuthenticated])
def user_profile_view(request):
    profile, _ = UserProfile.objects.get_or_create(
        user=request.user,
        defaults={
            'avatar_initial': request.user.username[0].upper()
            if request.user.username else 'U'
        }
    )

    if request.method in ['PATCH', 'PUT']:
        if 'name' in request.data:
            name_parts = str(request.data['name']).strip().split(' ', 1)
            request.user.first_name = name_parts[0]
            request.user.last_name = name_parts[1] if len(name_parts) > 1 else ''
            request.user.save()

        if 'email' in request.data:
            request.user.email = request.data['email']
            request.user.save()

        serializer = UserProfileSerializer(
            profile,
            data=request.data,
            partial=True
        )

        if serializer.is_valid():
            serializer.save()
            data = serializer.data
            data['name'] = f"{request.user.first_name} {request.user.last_name}".strip() or request.user.username
            return Response(data)

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST
        )

    serializer = UserProfileSerializer(profile)
    data = serializer.data
    data['name'] = f"{request.user.first_name} {request.user.last_name}".strip() or request.user.username
    return Response(data)


@api_view(['POST'])
@permission_classes([AllowAny])
def register(request):
    """
    Register new user account:
    - Validates full_name, email format, username uniqueness, password confirmation and strength
    - Hashes password securely via Django User model (PBKDF2)
    - Automatically establishes Django session and creates DRF Token
    - Pre-populates starter categories for isolated user workspace
    """
    serializer = RegisterSerializer(data=request.data)

    if serializer.is_valid():
        user = serializer.save()
        ensure_starter_categories(user)

        # Establish Django session
        login(request._request if hasattr(request, '_request') else request, user)

        token, _ = Token.objects.get_or_create(user=user)
        user_data = get_user_response_data(user, token)

        return Response(
            {
                'message': 'User registered successfully',
                'user': user_data,
                **user_data
            },
            status=status.HTTP_201_CREATED
        )

    return Response(
        serializer.errors,
        status=status.HTTP_400_BAD_REQUEST
    )


@api_view(['POST'])
@permission_classes([AllowAny])
def user_login(request):
    """
    Authenticate user by username or email.
    Establishes Django session via sessionid cookie and returns token for API clients.
    Rejects invalid credentials without leaking whether account exists.
    """
    identifier = str(
        request.data.get('identifier') or 
        request.data.get('username') or 
        request.data.get('email') or ''
    ).strip()
    password = request.data.get('password') or ''

    if not identifier or not password:
        return Response(
            {'error': 'Please provide both username/email and password.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    # If identifier is an email, find corresponding username
    target_username = identifier
    if '@' in identifier:
        user_by_email = User.objects.filter(email__iexact=identifier).first()
        if user_by_email:
            target_username = user_by_email.username

    user = authenticate(
        request=request._request if hasattr(request, '_request') else request,
        username=target_username,
        password=password
    )

    # Fallback attempt with raw identifier if different
    if user is None and target_username != identifier:
        user = authenticate(
            request=request._request if hasattr(request, '_request') else request,
            username=identifier,
            password=password
        )

    if user is not None and user.is_active:
        ensure_starter_categories(user)

        # Establish Django session
        login(request._request if hasattr(request, '_request') else request, user)

        token, _ = Token.objects.get_or_create(user=user)
        user_data = get_user_response_data(user, token)

        return Response(
            {
                'message': 'Login successful',
                'user': user_data,
                **user_data
            }
        )

    return Response(
        {'error': 'Invalid username/email or password.'},
        status=status.HTTP_401_UNAUTHORIZED
    )


@api_view(['POST', 'GET'])
@permission_classes([AllowAny])
def user_logout(request):
    """
    Log out active user:
    - Removes DRF Auth Token
    - Invalidates Django session cookie
    """
    if request.user and request.user.is_authenticated:
        try:
            Token.objects.filter(user=request.user).delete()
        except Exception:
            pass

    logout(request._request if hasattr(request, '_request') else request)

    return Response({'message': 'Logout successful'})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def change_password(request):
    user = request.user
    current_password = request.data.get('current_password')
    new_password = request.data.get('new_password')

    if not current_password or not new_password:
        return Response(
            {'error': 'Current password and new password are required.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    if not user.check_password(current_password):
        return Response(
            {'error': 'Current password is incorrect.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    if len(new_password) < 6:
        return Response(
            {'error': 'New password must be at least 6 characters.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    user.set_password(new_password)
    user.save()

    Token.objects.filter(user=user).delete()
    new_token = Token.objects.create(user=user)

    return Response(
        {
            'message': 'Password changed successfully',
            'token': new_token.key
        }
    )