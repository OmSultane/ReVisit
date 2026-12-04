from django.contrib import admin
from .models import Category, Content, Tag, Task, UserProfile

@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'user')


@admin.register(Content)
class ContentAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'title',
        'content_type',
        'category',
        'user',
        'is_favorite',
        'created_at'
    )

    list_filter = (
        'content_type',
        'category',
        'is_favorite'
    )

    search_fields = (
        'title',
        'description',
        'note_body'
    )

admin.site.register(Tag)
admin.site.register(UserProfile)


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ('id', 'title', 'priority', 'due_date', 'is_completed', 'user', 'created_at')
    list_filter = ('priority', 'is_completed')
    search_fields = ('title', 'description')