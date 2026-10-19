from rest_framework import serializers
from django.contrib.auth.models import User

from .models import (
    UserProfile,
    Category,
    Tag,
    Content
)


class RegisterSerializer(serializers.ModelSerializer):

    password = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = ['username', 'email', 'password']

    def create(self, validated_data):
        user = User.objects.create_user(
            username=validated_data['username'],
            email=validated_data.get('email', ''),
            password=validated_data['password']
        )

        UserProfile.objects.create(
            user=user,
            avatar_initial=user.username[0].upper()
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

    class Meta:
        model = Category
        fields = '__all__'
        read_only_fields = ['user']

    def get_count(self, obj):
        return obj.contents.count()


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

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data['category'] = instance.category.name if instance.category else ''
        data['category_id'] = instance.category.id if instance.category else None
        data['category_slug'] = instance.category.slug if instance.category else ''
        data['tags'] = [tag.name for tag in instance.tags.all()]
        data['file_url'] = self.get_file_url(instance)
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
                category = Category.objects.filter(user=user, name__iexact=str(cat_data).strip()).first()
                if not category and str(cat_data).strip():
                    category, _ = Category.objects.get_or_create(
                        user=user,
                        name=str(cat_data).strip()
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
                instance.category = Category.objects.filter(user=user, name__iexact=str(cat_data).strip()).first()
                if not instance.category and str(cat_data).strip():
                    instance.category, _ = Category.objects.get_or_create(
                        user=user,
                        name=str(cat_data).strip()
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