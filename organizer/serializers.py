# pyrefly: ignore[missing-import]
from rest_framework import serializers
# pyrefly: ignore[missing-import]
from django.contrib.auth.models import User

from .models import (
    UserProfile,
    Category,
    Tag,
    Content,
    Task
)


class RegisterSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(write_only=True, required=False, allow_blank=True, default='')
    email = serializers.EmailField(required=True)
    password = serializers.CharField(write_only=True, min_length=8, error_messages={
        'min_length': 'Password must be at least 8 characters long.'
    })
    confirm_password = serializers.CharField(write_only=True, required=True)

    class Meta:
        model = User
        fields = ['username', 'email', 'password', 'confirm_password', 'full_name']

    def validate_username(self, value):
        val = value.strip()
        if not val:
            raise serializers.ValidationError("Username cannot be empty.")
        if User.objects.filter(username__iexact=val).exists():
            raise serializers.ValidationError("A user with this username already exists.")
        return val

    def validate_email(self, value):
        val = value.strip().lower()
        if not val:
            raise serializers.ValidationError("Email address is required.")
        if User.objects.filter(email__iexact=val).exists():
            raise serializers.ValidationError("An account with this email address already exists.")
        return val

    def validate(self, attrs):
        if attrs.get('password') != attrs.get('confirm_password'):
            raise serializers.ValidationError({"confirm_password": "Passwords do not match."})
        return attrs

    def create(self, validated_data):
        validated_data.pop('confirm_password', None)
        full_name = validated_data.pop('full_name', '').strip()
        
        first_name = ''
        last_name = ''
        if full_name:
            parts = full_name.split(' ', 1)
            first_name = parts[0]
            last_name = parts[1] if len(parts) > 1 else ''

        user = User.objects.create_user(
            username=validated_data['username'],
            email=validated_data['email'],
            password=validated_data['password'],
            first_name=first_name,
            last_name=last_name
        )

        display_initial = (first_name or user.username)[0].upper() if (first_name or user.username) else 'U'
        UserProfile.objects.get_or_create(
            user=user,
            defaults={
                'avatar_initial': display_initial,
                'bio': f"DigitalVault workspace for {user.get_full_name() or user.username}."
            }
        )

        return user


class UserProfileSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source='user.username', read_only=True)
    email = serializers.EmailField(source='user.email', read_only=True)

    class Meta:
        model = UserProfile
        fields = '__all__'
        read_only_fields = ['user']


class CategorySerializer(serializers.ModelSerializer):
    count = serializers.SerializerMethodField()
    recentPreviews = serializers.SerializerMethodField()
    recent_previews = serializers.SerializerMethodField()
    accentClass = serializers.CharField(source='accent_class', read_only=True)

    class Meta:
        model = Category
        fields = '__all__'
        read_only_fields = ['user']

    def to_internal_value(self, data):
        mutable_data = data.dict() if hasattr(data, 'dict') else dict(data)
        if 'accentClass' in mutable_data and 'accent_class' not in mutable_data:
            mutable_data['accent_class'] = mutable_data.pop('accentClass')
        return super().to_internal_value(mutable_data)

    def get_count(self, obj):
        return obj.contents.count()

    def get_recent_previews(self, obj):
        previews = []
        for item in obj.contents.order_by('-created_at')[:3]:
            previews.append({
                'id': item.id,
                'title': item.title,
                'type': item.content_type,
                'content_type': item.content_type,
            })
        return previews

    def get_recentPreviews(self, obj):
        return self.get_recent_previews(obj)


class TagSerializer(serializers.ModelSerializer):

    class Meta:
        model = Tag
        fields = '__all__'
        read_only_fields = ['user']


class TagListField(serializers.Field):
    def to_representation(self, value):
        if hasattr(value, 'all'):
            return [t.name for t in value.all()]
        return [t.name if hasattr(t, 'name') else str(t) for t in value]

    def to_internal_value(self, data):
        if isinstance(data, str):
            data = [t.strip() for t in data.split(',') if t.strip()]
        elif not isinstance(data, list):
            raise serializers.ValidationError("Tags must be a list of strings or comma-separated string.")
        return [str(t).strip().lower() for t in data if str(t).strip()]


class ContentSerializer(serializers.ModelSerializer):
    category = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    category_id = serializers.IntegerField(required=False, allow_null=True, write_only=True)
    tags = TagListField(required=False)
    file = serializers.FileField(required=False, allow_null=True)
    file_url = serializers.SerializerMethodField()
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = Content
        fields = '__all__'
        read_only_fields = [
            'user',
            'storage_type',
            'file_name',
            'file_size',
            'file_type',
            'created_at',
            'updated_at'
        ]

    def _get_auth_token_param(self, request):
        if not request:
            return ''
        token = getattr(getattr(request, 'auth', None), 'key', None)
        if not token and hasattr(request, 'user') and request.user.is_authenticated:
            try:
                from rest_framework.authtoken.models import Token
                t = Token.objects.filter(user=request.user).first()
                if t:
                    token = t.key
            except Exception:
                pass
        return f"?token={token}" if token else ''

    def get_file_url(self, obj):
        if obj.file:
            request = self.context.get('request')
            token_param = self._get_auth_token_param(request)
            url = f"/api/content/{obj.id}/file/{token_param}"
            if request:
                return request.build_absolute_uri(url)
            return url
        return None

    def get_download_url(self, obj):
        if obj.file:
            request = self.context.get('request')
            token_param = self._get_auth_token_param(request)
            url = f"/api/content/{obj.id}/download/{token_param}"
            if request:
                return request.build_absolute_uri(url)
            return url
        return None

    def to_internal_value(self, data):
        mutable_data = data.dict() if hasattr(data, 'dict') else dict(data)

        # Inspect request.FILES in case file was attached in multipart form
        request = self.context.get('request')
        if request and hasattr(request, 'FILES'):
            if 'file' in request.FILES:
                mutable_data['file'] = request.FILES['file']
            elif 'fileData' in request.FILES:
                mutable_data['file'] = request.FILES['fileData']

        # Normalize camelCase inputs to model snake_case fields
        if 'type' in mutable_data and 'content_type' not in mutable_data:
            mutable_data['content_type'] = mutable_data.pop('type')
        if 'storageType' in mutable_data and 'storage_type' not in mutable_data:
            mutable_data['storage_type'] = mutable_data.pop('storageType')
        if 'isFavorite' in mutable_data and 'is_favorite' not in mutable_data:
            val = mutable_data.pop('isFavorite')
            mutable_data['is_favorite'] = val in [True, 'true', 'True', 1, '1']
        if 'whySaved' in mutable_data and 'why_saved' not in mutable_data:
            mutable_data['why_saved'] = mutable_data.pop('whySaved')
        if 'noteBody' in mutable_data and 'note_body' not in mutable_data:
            mutable_data['note_body'] = mutable_data.pop('noteBody')
        if 'revisitStatus' in mutable_data and 'revisit_status' not in mutable_data:
            mutable_data['revisit_status'] = mutable_data.pop('revisitStatus')
        if 'resourceType' in mutable_data and 'resource_type' not in mutable_data:
            mutable_data['resource_type'] = mutable_data.pop('resourceType')
        if 'fileData' in mutable_data and 'file' not in mutable_data:
            mutable_data['file'] = mutable_data.pop('fileData')

        return super().to_internal_value(mutable_data)

    def validate(self, attrs):
        content_type = attrs.get('content_type')
        if not content_type and self.instance:
            content_type = self.instance.content_type

        file = attrs.get('file')
        url = attrs.get('url') if 'url' in attrs else (self.instance.url if self.instance else None)
        note_body = attrs.get('note_body') if 'note_body' in attrs else (self.instance.note_body if self.instance else None)

        is_update = self.instance is not None
        existing_file = self.instance.file if self.instance else None

        from organizer.validators import validate_content_payload
        try:
            detected_mime = validate_content_payload(
                content_type=content_type,
                file=file,
                url=url,
                note_body=note_body,
                is_update=is_update,
                existing_file=existing_file
            )
            if detected_mime and file:
                attrs['file_type'] = detected_mime
        except serializers.ValidationError:
            raise
        except Exception as e:
            if hasattr(e, 'message_dict'):
                raise serializers.ValidationError(e.message_dict)
            elif hasattr(e, 'messages'):
                raise serializers.ValidationError({'file': e.messages[0]})
            raise serializers.ValidationError({'file': str(e)})

        return attrs

    def to_representation(self, instance):
        import os
        from django.utils import timezone

        data = super().to_representation(instance)

        # Category references
        data['category'] = instance.category.name if instance.category else ''
        data['category_id'] = instance.category.id if instance.category else None
        data['categoryId'] = instance.category.slug if instance.category else ''
        data['category_slug'] = instance.category.slug if instance.category else ''
        data['tags'] = [tag.name for tag in instance.tags.all()]

        # File & Media
        file_url = self.get_file_url(instance)
        download_url = self.get_download_url(instance)
        data['file_url'] = file_url
        data['download_url'] = download_url
        data['thumbnailUrl'] = file_url if instance.content_type == 'image' and file_url else ''

        if instance.file:
            ext = os.path.splitext(instance.file_name or instance.file.name)[1].lower().replace('.', '')
            data['fileData'] = {
                'name': instance.file_name or os.path.basename(instance.file.name),
                'size': instance.file_size or 0,
                'type': instance.file_type or '',
                'extension': ext.upper()
            }
            data['file_extension'] = ext.upper()
        else:
            data['fileData'] = None
            data['file_extension'] = ''

        # Frontend camelCase aliases
        data['type'] = instance.content_type
        data['storageType'] = instance.storage_type
        data['isFavorite'] = instance.is_favorite
        data['whySaved'] = instance.why_saved or ''
        data['noteBody'] = instance.note_body or ''
        data['revisitStatus'] = instance.revisit_status
        data['resourceType'] = instance.resource_type or instance.content_type.capitalize()
        data['platform'] = instance.platform or (
            'YouTube' if instance.content_type == 'video' and instance.url else ('Website' if instance.storage_type == 'external' else '')
        )

        # Relative date & timestamp
        if instance.created_at:
            data['timestamp'] = int(instance.created_at.timestamp() * 1000)
            now = timezone.now()
            diff_days = (now.date() - instance.created_at.date()).days
            if diff_days == 0:
                data['dateDisplay'] = 'Today'
            elif diff_days == 1:
                data['dateDisplay'] = 'Yesterday'
            elif diff_days < 7:
                data['dateDisplay'] = f'{diff_days} days ago'
            else:
                data['dateDisplay'] = instance.created_at.strftime('%b %d, %Y')
        else:
            data['timestamp'] = 0
            data['dateDisplay'] = 'Recently'

        return data

    def create(self, validated_data):
        request = self.context.get('request')
        user = validated_data.get('user') or (request.user if request else None)

        tags_data = validated_data.pop('tags', None)
        cat_data = validated_data.pop('category', None)
        cat_id = validated_data.pop('category_id', None)

        category = None
        if cat_id and user:
            category = Category.objects.filter(user=user, id=cat_id).first()
        elif cat_data and user:
            if isinstance(cat_data, str) and cat_data.isdigit():
                category = Category.objects.filter(user=user, id=int(cat_data)).first()
            else:
                cat_str = str(cat_data).strip()
                category = (
                    Category.objects.filter(user=user, name__iexact=cat_str).first() or
                    Category.objects.filter(user=user, slug__iexact=cat_str).first()
                )
                if not category and cat_str:
                    category, _ = Category.objects.get_or_create(
                        user=user,
                        name=cat_str
                    )

        if category:
            validated_data['category'] = category

        uploaded_file = validated_data.get('file')
        if uploaded_file:
            validated_data['storage_type'] = 'stored'
            if 'file_name' not in validated_data or not validated_data['file_name']:
                validated_data['file_name'] = getattr(uploaded_file, 'name', '')
            if 'file_size' not in validated_data or not validated_data['file_size']:
                validated_data['file_size'] = getattr(uploaded_file, 'size', None)

        content = Content.objects.create(**validated_data)

        if tags_data is not None and user:
            for tag_name in tags_data:
                cleaned = str(tag_name).strip().lower()
                if cleaned:
                    tag, _ = Tag.objects.get_or_create(user=user, name=cleaned)
                    content.tags.add(tag)

        return content

    def update(self, instance, validated_data):
        request = self.context.get('request')
        user = request.user if request else instance.user

        tags_data = validated_data.pop('tags', None)
        cat_data = validated_data.pop('category', None)
        cat_id = validated_data.pop('category_id', None)

        if cat_id is not None:
            if cat_id:
                instance.category = Category.objects.filter(user=user, id=cat_id).first()
            else:
                instance.category = None
        elif cat_data is not None:
            if cat_data == '':
                instance.category = None
            elif isinstance(cat_data, str) and cat_data.isdigit():
                instance.category = Category.objects.filter(user=user, id=int(cat_data)).first()
            else:
                cat_str = str(cat_data).strip()
                instance.category = (
                    Category.objects.filter(user=user, name__iexact=cat_str).first() or
                    Category.objects.filter(user=user, slug__iexact=cat_str).first()
                )
                if not instance.category and cat_str:
                    instance.category, _ = Category.objects.get_or_create(
                        user=user,
                        name=cat_str
                    )

        old_file_name = instance.file.name if instance.file else None
        replacement_file = validated_data.get('file')

        if replacement_file:
            instance.storage_type = 'stored'
            instance.file_name = getattr(replacement_file, 'name', '')
            instance.file_size = getattr(replacement_file, 'size', None)
            if 'file_type' in validated_data:
                instance.file_type = validated_data['file_type']

        for attr, value in validated_data.items():
            setattr(instance, attr, value)

        instance.save()

        # Clean up previous file only after successful save and if replaced
        if replacement_file and old_file_name and old_file_name != instance.file.name:
            try:
                storage = instance.file.storage
                if storage.exists(old_file_name):
                    other_refs = Content.objects.filter(file=old_file_name).exclude(pk=instance.pk).exists()
                    if not other_refs:
                        storage.delete(old_file_name)
            except Exception:
                pass

        if tags_data is not None and user:
            instance.tags.clear()
            for tag_name in tags_data:
                cleaned = str(tag_name).strip().lower()
                if cleaned:
                    tag, _ = Tag.objects.get_or_create(user=user, name=cleaned)
                    instance.tags.add(tag)

        return instance


class TaskSerializer(serializers.ModelSerializer):
    class Meta:
        model = Task
        fields = [
            'id',
            'title',
            'description',
            'due_date',
            'priority',
            'is_completed',
            'created_at',
            'updated_at'
        ]
        read_only_fields = ['id', 'user', 'created_at', 'updated_at']

    def to_internal_value(self, data):
        mutable_data = data.dict() if hasattr(data, 'dict') else dict(data)

        # Normalize camelCase inputs
        if 'isCompleted' in mutable_data and 'is_completed' not in mutable_data:
            val = mutable_data.pop('isCompleted')
            mutable_data['is_completed'] = val in [True, 'true', 'True', 1, '1']
        elif 'is_completed' in mutable_data:
            val = mutable_data['is_completed']
            mutable_data['is_completed'] = val in [True, 'true', 'True', 1, '1']

        if 'dueDate' in mutable_data and 'due_date' not in mutable_data:
            mutable_data['due_date'] = mutable_data.pop('dueDate')

        # Convert empty string due_date to None
        if 'due_date' in mutable_data and mutable_data['due_date'] in ['', None]:
            mutable_data['due_date'] = None

        if 'priority' in mutable_data and isinstance(mutable_data['priority'], str):
            mutable_data['priority'] = mutable_data['priority'].strip().lower()

        return super().to_internal_value(mutable_data)

    def validate_title(self, value):
        val = value.strip()
        if not val:
            raise serializers.ValidationError("Task title cannot be empty.")
        return val

    def validate_priority(self, value):
        val = str(value).strip().lower()
        allowed = ['low', 'medium', 'high']
        if val not in allowed:
            raise serializers.ValidationError(f"Invalid priority. Allowed choices: {', '.join(allowed)}")
        return val

    def to_representation(self, instance):
        import datetime
        data = super().to_representation(instance)

        # Priority labels
        display = instance.get_priority_display()
        data['priority'] = instance.priority.lower()
        data['priority_label'] = f"{display} Priority"
        data['priorityLabel'] = f"{display} Priority"

        # CamelCase aliases for frontend
        data['isCompleted'] = instance.is_completed
        data['dueDate'] = instance.due_date.isoformat() if instance.due_date else None

        # Due date display formatting
        if instance.due_date:
            today = datetime.date.today()
            diff = (instance.due_date - today).days
            is_overdue = (not instance.is_completed) and (diff < 0)
            is_due_today = diff == 0
            data['is_overdue'] = is_overdue
            data['isOverdue'] = is_overdue
            data['is_due_today'] = is_due_today
            data['isDueToday'] = is_due_today

            if diff == 0:
                due_display = 'Today'
            elif diff == 1:
                due_display = 'Tomorrow'
            elif diff == -1:
                due_display = f'Yesterday ({instance.due_date.strftime("%b %d")})'
            elif diff < -1:
                due_display = f'{abs(diff)}d overdue ({instance.due_date.strftime("%b %d")})'
            else:
                due_display = instance.due_date.strftime('%b %d, %Y')
            data['due_date_display'] = due_display
            data['dueDateDisplay'] = due_display
        else:
            data['is_overdue'] = False
            data['isOverdue'] = False
            data['is_due_today'] = False
            data['isDueToday'] = False
            data['due_date_display'] = 'No due date'
            data['dueDateDisplay'] = 'No due date'

        return data

    def create(self, validated_data):
        request = self.context.get('request')
        if 'user' not in validated_data and request:
            validated_data['user'] = request.user
        return super().create(validated_data)