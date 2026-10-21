# pyrefly: ignore[missing-import]
from rest_framework import serializers
# pyrefly: ignore[missing-import]
from django.contrib.auth.models import User

from .models import (
    UserProfile,
    Category,
    Tag,
    Content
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
    file_url = serializers.SerializerMethodField()

    class Meta:
        model = Content
        fields = '__all__'
        read_only_fields = [
            'user',
            'storage_type',
            'file_name',
            'file_size',
            'created_at',
            'updated_at'
        ]

    def get_file_url(self, obj):
        if obj.file:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.file.url)
            return obj.file.url
        return None

    def to_internal_value(self, data):
        mutable_data = data.dict() if hasattr(data, 'dict') else dict(data)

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
        data['file_url'] = file_url
        data['thumbnailUrl'] = file_url if instance.content_type == 'image' and file_url else ''
        if instance.file:
            data['fileData'] = {
                'name': instance.file_name or os.path.basename(instance.file.name),
                'size': instance.file_size or 0
            }
        else:
            data['fileData'] = None

        # Frontend camelCase aliases
        data['type'] = instance.content_type
        data['storageType'] = instance.storage_type
        data['isFavorite'] = instance.is_favorite
        data['whySaved'] = instance.why_saved or ''
        data['noteBody'] = instance.note_body or ''
        data['revisitStatus'] = instance.revisit_status
        data['resourceType'] = instance.resource_type or instance.content_type.capitalize()
        data['platform'] = instance.platform or (
            'YouTube' if instance.content_type == 'video' else ('Website' if instance.storage_type == 'external' else '')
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

        for attr, value in validated_data.items():
            setattr(instance, attr, value)

        instance.save()

        if tags_data is not None and user:
            instance.tags.clear()
            for tag_name in tags_data:
                cleaned = str(tag_name).strip().lower()
                if cleaned:
                    tag, _ = Tag.objects.get_or_create(user=user, name=cleaned)
                    instance.tags.add(tag)

        return instance