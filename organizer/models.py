import os
from django.db import models
from django.contrib.auth.models import User


class UserProfile(models.Model):
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='profile'
    )
    bio = models.TextField(blank=True)
    avatar_initial = models.CharField(max_length=1, blank=True)
    theme = models.CharField(max_length=20, default='light')
    view_density = models.CharField(max_length=20, default='comfortable')
    default_sort = models.CharField(max_length=50, default='newest')
    show_recent_dashboard = models.BooleanField(default=True)
    show_favorites_dashboard = models.BooleanField(default=True)

    def __str__(self):
        return self.user.username


class Category(models.Model):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='categories'
    )
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=100, blank=True)
    icon = models.CharField(max_length=50, blank=True)
    accent_class = models.CharField(max_length=50, blank=True)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True, null=True)
    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'name'],
                name='unique_category_per_user'
            )
        ]

    def save(self, *args, **kwargs):
        if not self.slug and self.name:
            from django.utils.text import slugify
            self.slug = slugify(self.name)
        if not self.icon:
            self.icon = 'folder-git'
        if not self.accent_class:
            self.accent_class = 'cat-coding'
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Tag(models.Model):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='tags'
    )
    name = models.CharField(max_length=100)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'name'],
                name='unique_tag_per_user'
            )
        ]

    def __str__(self):
        return self.name


def content_file_upload_path(instance, filename):
    import uuid
    from django.utils.text import get_valid_filename
    clean_name = get_valid_filename(filename) or 'file'
    user_id = instance.user_id if instance.user_id else 'common'
    unique_suffix = uuid.uuid4().hex[:10]
    return f"content/user_{user_id}/{unique_suffix}_{clean_name}"


class Content(models.Model):

    CONTENT_TYPES = [
        ('document', 'Document'),
        ('image', 'Image'),
        ('video', 'Video'),
        ('note', 'Note'),
        ('link', 'Link'),
    ]

    STORAGE_TYPES = [
        ('stored', 'Stored'),
        ('external', 'External'),
    ]

    REVISIT_STATUSES = [
        ('to-revisit', 'To Revisit'),
        ('in-progress', 'In Progress'),
        ('revisited', 'Revisited'),
    ]

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='contents'
    )

    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='contents'
    )

    tags = models.ManyToManyField(
        Tag,
        blank=True,
        related_name='contents'
    )

    title = models.CharField(max_length=200)

    content_type = models.CharField(
        max_length=20,
        choices=CONTENT_TYPES
    )

    storage_type = models.CharField(
        max_length=20,
        choices=STORAGE_TYPES,
        default='stored'
    )

    description = models.TextField(blank=True)

    url = models.URLField(
        blank=True,
        null=True
    )

    file = models.FileField(
        upload_to=content_file_upload_path,
        blank=True,
        null=True
    )

    file_name = models.CharField(
        max_length=255,
        blank=True
    )

    file_size = models.BigIntegerField(
        null=True,
        blank=True
    )

    file_type = models.CharField(
        max_length=100,
        blank=True
    )

    note_body = models.TextField(
        blank=True,
        null=True
    )

    platform = models.CharField(
        max_length=100,
        blank=True
    )

    resource_type = models.CharField(
        max_length=100,
        blank=True
    )

    why_saved = models.TextField(
        blank=True
    )

    revisit_status = models.CharField(
        max_length=20,
        choices=REVISIT_STATUSES,
        default='to-revisit'
    )

    is_favorite = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if self.file:
            self.storage_type = 'stored'

            if not self.file_name:
                self.file_name = os.path.basename(self.file.name)

            if not self.file_size:
                try:
                    self.file_size = self.file.size
                except Exception:
                    pass

            if not self.file_type and hasattr(self.file, 'content_type'):
                self.file_type = self.file.content_type

        elif self.url:
            self.storage_type = 'external'

        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.file:
            try:
                storage = self.file.storage
                if storage.exists(self.file.name):
                    # Ensure no other record references the same file path before deleting
                    other_refs = Content.objects.filter(file=self.file.name).exclude(pk=self.pk).exists()
                    if not other_refs:
                        storage.delete(self.file.name)
            except Exception:
                pass

        super().delete(*args, **kwargs)

    def __str__(self):
        return self.title


class Task(models.Model):
    PRIORITY_CHOICES = [
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
    ]

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='tasks'
    )
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    due_date = models.DateField(null=True, blank=True)
    priority = models.CharField(
        max_length=10,
        choices=PRIORITY_CHOICES,
        default='medium'
    )
    is_completed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'is_completed']),
            models.Index(fields=['user', 'due_date']),
            models.Index(fields=['user', 'priority']),
        ]

    def __str__(self):
        return f"{self.title} ({'Done' if self.is_completed else 'Pending'})"