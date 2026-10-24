import os
from pathlib import Path
from datetime import timedelta
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from django.utils import timezone
from django.conf import settings
from PIL import Image, ImageDraw, ImageFont

from organizer.models import Category, Tag, Content, UserProfile
from organizer.views import DEFAULT_STARTER_CATEGORIES


def get_default_font(size=14):
    try:
        # Try common Windows TrueType fonts
        font_paths = [
            "C:\\Windows\\Fonts\\segoeui.ttf",
            "C:\\Windows\\Fonts\\arial.ttf",
            "C:\\Windows\\Fonts\\calibri.ttf",
        ]
        for fp in font_paths:
            if os.path.exists(fp):
                return ImageFont.truetype(fp, size)
    except Exception:
        pass
    return ImageFont.load_default()


def generate_ui_mockup_image(filepath):
    width, height = 800, 500
    img = Image.new('RGB', (width, height), color=(15, 23, 42))  # slate-900
    draw = ImageDraw.Draw(img)

    f_title = get_default_font(22)
    f_body = get_default_font(13)
    f_sm = get_default_font(11)

    # Outer border
    draw.rectangle([(10, 10), (width - 10, height - 10)], outline=(51, 65, 85), width=1)

    # Topbar
    draw.rectangle([(10, 10), (width - 10, 55)], fill=(30, 41, 59))
    draw.ellipse([(25, 22), (45, 42)], fill=(99, 102, 241))
    draw.text((55, 24), "DigitalVault UI Design System", fill=(248, 250, 252), font=f_title)
    draw.rectangle([(550, 22), (760, 44)], outline=(71, 85, 105), fill=(15, 23, 42))
    draw.text((565, 26), "Search resources (Ctrl+K)...", fill=(148, 163, 184), font=f_sm)

    # Stat metric cards
    colors = [
        ((99, 102, 241), "15 Items", "Total Content"),
        ((16, 185, 129), "4 Active", "Categories"),
        ((245, 158, 11), "6 Starred", "Favorites"),
        ((236, 72, 153), "98%", "Organizer Health")
    ]
    card_w = 175
    for i, (col, stat, label) in enumerate(colors):
        x = 30 + i * (card_w + 15)
        y = 75
        draw.rectangle([(x, y), (x + card_w, y + 80)], fill=(30, 41, 59), outline=(51, 65, 85))
        draw.rectangle([(x, y), (x + 5, y + 80)], fill=col)
        draw.text((x + 16, y + 15), stat, fill=(255, 255, 255), font=f_title)
        draw.text((x + 16, y + 48), label, fill=(148, 163, 184), font=f_body)

    # Content card previews (3 cards)
    card_preview_w = 230
    previews = [
        ("Java Collections Mastery", "Document - Stored", (59, 130, 246)),
        ("Spring Boot Microservices", "Notes - Markdown", (245, 158, 11)),
        ("Cloud Architecture VPC", "Diagram - Image", (16, 185, 129))
    ]
    for i, (title, sub, badge_col) in enumerate(previews):
        cx = 30 + i * (card_preview_w + 35)
        cy = 180
        draw.rectangle([(cx, cy), (cx + card_preview_w, cy + 240)], fill=(30, 41, 59), outline=(71, 85, 105))
        # Card inner preview
        draw.rectangle([(cx + 10, cy + 10), (cx + card_preview_w - 10, cy + 110)], fill=(15, 23, 42))
        draw.rectangle([(cx + 20, cy + 20), (cx + 80, cy + 36)], fill=badge_col)
        draw.text((cx + 25, cy + 22), "Active", fill=(255, 255, 255), font=f_sm)
        # Card details
        draw.text((cx + 12, cy + 125), title, fill=(241, 245, 249), font=f_body)
        draw.text((cx + 12, cy + 150), sub, fill=(148, 163, 184), font=f_sm)
        # Progress/tag pill
        draw.rectangle([(cx + 12, cy + 180), (cx + 70, cy + 196)], outline=(71, 85, 105), fill=(30, 41, 59))
        draw.text((cx + 18, cy + 182), "#study", fill=(148, 163, 184), font=f_sm)
        draw.rectangle([(cx + 80, cy + 180), (cx + 150, cy + 196)], outline=(71, 85, 105), fill=(30, 41, 59))
        draw.text((cx + 86, cy + 182), "#backend", fill=(148, 163, 184), font=f_sm)

    # Footer color palette dots
    draw.text((30, 450), "Harmonious Color Tokens:", fill=(148, 163, 184), font=f_body)
    palette = [(99, 102, 241), (59, 130, 246), (16, 185, 129), (245, 158, 11), (239, 68, 68), (168, 85, 247)]
    for i, col in enumerate(palette):
        px = 220 + i * 28
        draw.ellipse([(px, 452), (px + 16, 468)], fill=col)

    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    img.save(filepath, format='PNG')


def generate_cloud_architecture_image(filepath):
    width, height = 800, 500
    img = Image.new('RGB', (width, height), color=(11, 19, 43))  # navy-950
    draw = ImageDraw.Draw(img)

    f_title = get_default_font(20)
    f_body = get_default_font(13)
    f_sm = get_default_font(11)

    # Header
    draw.rectangle([(10, 10), (width - 10, 55)], fill=(28, 37, 65))
    draw.text((30, 22), "AWS Multi-AZ Cloud Architecture & VPC Topology", fill=(255, 255, 255), font=f_title)

    # VPC outer box
    draw.rectangle([(30, 75), (width - 30, height - 30)], outline=(58, 134, 255), width=2)
    draw.text((45, 85), "Amazon VPC (10.0.0.0/16) - Production US-East-1", fill=(58, 134, 255), font=f_body)

    # Internet Gateway
    draw.rectangle([(320, 110), (480, 145)], fill=(255, 0, 110), outline=(255, 255, 255))
    draw.text((345, 120), "Internet Gateway", fill=(255, 255, 255), font=f_body)
    draw.line([(400, 145), (400, 175)], fill=(255, 255, 255), width=2)

    # Public Subnet (ALB)
    draw.rectangle([(60, 175), (740, 250)], outline=(131, 56, 236), fill=(20, 24, 45))
    draw.text((75, 185), "Public Subnet (DMZ - 10.0.1.0/24)", fill=(131, 56, 236), font=f_sm)

    # Application Load Balancer
    draw.rectangle([(300, 200), (500, 235)], fill=(58, 134, 255))
    draw.text((330, 210), "Application Load Balancer", fill=(255, 255, 255), font=f_body)

    # Lines to private subnet instances
    draw.line([(400, 235), (200, 285)], fill=(148, 163, 184), width=2)
    draw.line([(400, 235), (400, 285)], fill=(148, 163, 184), width=2)
    draw.line([(400, 235), (600, 285)], fill=(148, 163, 184), width=2)

    # Private Application Subnet
    draw.rectangle([(60, 280), (740, 370)], outline=(56, 176, 0), fill=(20, 30, 45))
    draw.text((75, 288), "Private Subnet - Auto Scaling App Cluster (10.0.2.0/24)", fill=(56, 176, 0), font=f_sm)

    # App instances
    apps = [("Django App 1 (AZ-a)", 130), ("Django App 2 (AZ-b)", 330), ("Django App 3 (AZ-c)", 530)]
    for name, ax in apps:
        draw.rectangle([(ax, 310), (ax + 150, 350)], fill=(56, 176, 0), outline=(255, 255, 255))
        draw.text((ax + 10, 322), name, fill=(255, 255, 255), font=f_sm)

    # Database layer
    draw.rectangle([(60, 395), (740, 455)], outline=(255, 183, 3), fill=(30, 25, 45))
    draw.text((75, 402), "Database Subnet - Multi-AZ Cluster (10.0.3.0/24)", fill=(255, 183, 3), font=f_sm)

    draw.rectangle([(220, 418), (380, 448)], fill=(255, 183, 3))
    draw.text((245, 426), "Primary DB (Read/Write)", fill=(0, 0, 0), font=f_sm)

    draw.rectangle([(440, 418), (600, 448)], outline=(255, 183, 3), fill=(40, 35, 55))
    draw.text((465, 426), "Standby Replica (Sync)", fill=(255, 183, 3), font=f_sm)

    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    img.save(filepath, format='PNG')


def generate_system_flow_image(filepath):
    width, height = 800, 500
    img = Image.new('RGB', (width, height), color=(30, 27, 75))  # indigo-950
    draw = ImageDraw.Draw(img)

    f_title = get_default_font(20)
    f_body = get_default_font(13)
    f_sm = get_default_font(11)

    # Title
    draw.rectangle([(10, 10), (width - 10, 55)], fill=(49, 46, 129))
    draw.text((30, 22), "DigitalVault Full-Stack Architecture & Data Flow", fill=(255, 255, 255), font=f_title)

    boxes = [
        (40, 150, 200, 220, (99, 102, 241), "Frontend Client (SPA)", [
            "HTML5 + Vanilla JS",
            "Stateful dataStore",
            "Dynamic Filtering",
            "CSS Design Tokens"
        ]),
        (300, 150, 200, 220, (14, 165, 233), "Django REST Framework", [
            "Token & CSRF Auth",
            "ModelViewSets",
            "ContentSerializer",
            "Inline File Streaming"
        ]),
        (560, 150, 200, 220, (16, 185, 129), "Persistence Storage", [
            "SQLite Relational DB",
            "Media Root Directory",
            "Row-Level Isolation",
            "Category & Tag Indexes"
        ])
    ]

    for x, y, w, h, col, heading, items in boxes:
        draw.rectangle([(x, y), (x + w, y + h)], outline=col, fill=(17, 24, 39), width=2)
        draw.rectangle([(x, y), (x + w, y + 40)], fill=col)
        draw.text((x + 10, y + 12), heading, fill=(255, 255, 255), font=f_body)
        for idx, text in enumerate(items):
            draw.text((x + 15, y + 55 + idx * 35), f"- {text}", fill=(209, 213, 219), font=f_sm)

    # Arrows between boxes
    # Client -> Server
    draw.line([(240, 220), (300, 220)], fill=(255, 255, 255), width=3)
    draw.polygon([(295, 215), (305, 220), (295, 225)], fill=(255, 255, 255))
    draw.text((245, 195), "REST/JSON", fill=(245, 158, 11), font=f_sm)

    # Server -> Storage
    draw.line([(500, 220), (560, 220)], fill=(255, 255, 255), width=3)
    draw.polygon([(555, 215), (565, 220), (555, 225)], fill=(255, 255, 255))
    draw.text((505, 195), "SQL / Files", fill=(245, 158, 11), font=f_sm)

    # Bottom summary box
    draw.rectangle([(40, 400), (760, 465)], fill=(17, 24, 39), outline=(99, 102, 241))
    draw.text((55, 412), "Key Architectural Safeguards:", fill=(245, 158, 11), font=f_body)
    draw.text((55, 435), "1. Strictly scoped user_id querysets | 2. Content-Disposition inline streaming | 3. Multi-view SPA state synchronization", fill=(209, 213, 219), font=f_sm)

    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    img.save(filepath, format='PNG')


def generate_pdf_document(filepath, title, sections):
    width, height = 612, 792  # Standard US Letter
    img = Image.new('RGB', (width, height), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    f_title = get_default_font(20)
    f_header = get_default_font(13)
    f_body = get_default_font(11)
    f_sub = get_default_font(10)

    # Top banner
    draw.rectangle([(0, 0), (width, 80)], fill=(30, 41, 59))
    draw.text((40, 25), title, fill=(255, 255, 255), font=f_title)
    draw.text((40, 55), "DigitalVault Technical Document Series | Confidential & Personal Reference", fill=(148, 163, 184), font=f_sub)

    # Border
    draw.rectangle([(20, 20), (width - 20, height - 20)], outline=(203, 213, 225), width=1)

    y = 105
    for sec_num, sec_title, text_lines in sections:
        draw.rectangle([(40, y), (width - 40, y + 26)], fill=(241, 245, 249))
        draw.rectangle([(40, y), (44, y + 26)], fill=(59, 130, 246))
        draw.text((55, y + 5), f"{sec_num}. {sec_title}", fill=(30, 41, 59), font=f_header)
        y += 35
        for line in text_lines:
            draw.text((55, y), line, fill=(51, 65, 85), font=f_body)
            y += 18
        y += 12

    # Footer
    draw.line([(40, height - 50), (width - 40, height - 50)], fill=(226, 232, 240), width=1)
    draw.text((40, height - 42), "DigitalVault Personal Content Organizer - Powered by Django & SQLite", fill=(148, 163, 184), font=f_sub)
    draw.text((width - 100, height - 42), "Page 1 of 1", fill=(148, 163, 184), font=f_sub)

    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    img.save(filepath, "PDF")


class Command(BaseCommand):
    help = "Seed DigitalVault with at least 12 realistic sample content items across all types"

    def add_arguments(self, parser):
        parser.add_argument(
            '--username',
            type=str,
            default='om',
            help='Username of the user to associate seeded content with'
        )

    def handle(self, *args, **options):
        username = options['username']
        self.stdout.write(f"Seeding content for user: {username}...")

        user, created = User.objects.get_or_create(
            username=username,
            defaults={
                'email': f"{username}@example.com",
                'first_name': username.capitalize(),
                'last_name': 'Vault'
            }
        )
        if created:
            user.set_password('password123')
            user.save()
            self.stdout.write(self.style.SUCCESS(f"Created user {username} with password 'password123'"))

        UserProfile.objects.get_or_create(
            user=user,
            defaults={
                'bio': f"Computer Science student & full-stack developer organizing notes, code, and resources in DigitalVault.",
                'avatar_initial': username[0].upper(),
                'theme': 'light',
                'view_density': 'comfortable'
            }
        )

        # 1. Ensure Categories exist
        categories = {}
        for cat_data in DEFAULT_STARTER_CATEGORIES:
            cat_obj, _ = Category.objects.get_or_create(
                user=user,
                name=cat_data['name'],
                defaults={
                    'icon': cat_data['icon'],
                    'accent_class': cat_data['accent_class'],
                    'description': cat_data['description']
                }
            )
            categories[cat_data['name'].lower()] = cat_obj

        # 2. Prepare media paths
        user_media_dir = Path(settings.MEDIA_ROOT) / "content" / f"user_{user.id}"
        os.makedirs(user_media_dir, exist_ok=True)

        # 3. Generate stored files
        pdf_java = user_media_dir / "java_collections_mastery_guide.pdf"
        generate_pdf_document(
            pdf_java,
            "Java Collections Mastery & Architecture Guide",
            [
                ("1", "Hierarchy Overview & Interface Contracts", [
                    "Java Collections Framework separates interfaces (Collection, List, Set, Queue, Map) from concrete implementations.",
                    "Collection extends Iterable, enabling foreach iteration and spliterator stream pipeline parallelization."
                ]),
                ("2", "ArrayList Memory Layout & Amortized Complexity", [
                    "Backing array doubles capacity with growth factor (newCapacity = oldCapacity + (oldCapacity >> 1)).",
                    "Random access lookup by index is O(1); intermediate insertion or removal requires System.arraycopy shifting."
                ]),
                ("3", "HashMap Internal Hashing & Treeification", [
                    "Keys use hashCode() with supplementary bit-mixing (h ^ (h >>> 16)) to distribute bits across power-of-two table bins.",
                    "Bins convert from singly linked lists to Red-Black Trees when length exceeds TREEIFY_THRESHOLD (8)."
                ]),
                ("4", "Concurrent Collections & Thread Safety", [
                    "ConcurrentHashMap avoids whole-table locks via volatile node reads, CAS on empty bins, and synchronized node heads."
                ])
            ]
        )

        pdf_python = user_media_dir / "python_programming_guide.pdf"
        generate_pdf_document(
            pdf_python,
            "Python Programming: Advanced Idioms & Design Patterns",
            [
                ("1", "Metaclasses & Dunder Methods", [
                    "Classes in Python are instances of type. Overriding __new__ and __init_subclass__ enables declarative schema validation.",
                    "Dunder protocols (__enter__, __exit__, __iter__, __next__, __call__) define custom object semantics."
                ]),
                ("2", "Generators, Coroutines & Memory Efficiency", [
                    "Generators preserve execution frames with yield, streaming infinite sequences without materializing lists in RAM.",
                    "Generator delegation via yield from propagates return values and handles exceptions across sub-generators."
                ]),
                ("3", "Asynchronous Concurrency with asyncio", [
                    "Single-threaded cooperative multitasking using an event loop, Task schedulers, and Future callbacks.",
                    "async def declares non-blocking coroutines; await yields control back to loop during network I/O."
                ])
            ]
        )

        pdf_arch = user_media_dir / "digitalvault_system_architecture.pdf"
        generate_pdf_document(
            pdf_arch,
            "DigitalVault System Architecture & API Specification",
            [
                ("1", "System Context & Component Topology", [
                    "DigitalVault delivers a responsive single-page web interface coupled with a modular Django REST Framework backend.",
                    "Persistence tier utilizes SQLite for structured relational metadata and local media disk storage for uploads."
                ]),
                ("2", "REST API Data Contracts & Serialization", [
                    "Standardized endpoints: /api/content/ (CRUD), /api/categories/, /api/tasks/, and /api/auth/.",
                    "Serializers automatically map between camelCase frontend payloads and snake_case database schema fields."
                ]),
                ("3", "Row-Level Multi-Tenant Isolation", [
                    "All ModelViewSet querysets are strictly constrained to request.user. Injected user attribution prevents data tampering.",
                    "Direct media downloads are secured via inline streaming endpoints with Token authentication query verification."
                ])
            ]
        )

        img_ui = user_media_dir / "ui_design_inspiration.png"
        generate_ui_mockup_image(img_ui)

        img_cloud = user_media_dir / "cloud_architecture_diagram.png"
        generate_cloud_architecture_image(img_cloud)

        img_flow = user_media_dir / "digitalvault_fullstack_flow.png"
        generate_system_flow_image(img_flow)

        # 4. Realistic sample items specification (15 items)
        now = timezone.now()
        sample_items = [
            # --- 3 Documents ---
            {
                'title': 'Java Collections Notes',
                'content_type': 'document',
                'storage_type': 'stored',
                'category': categories['study'],
                'tags': ['java', 'dsa', 'collections', 'backend'],
                'description': 'Important concepts and examples for Java Collections framework including List, Set, and Map internals, red-black treeification, and CAS thread safety.',
                'file_path': pdf_java,
                'file_name': 'Java_Collections_Mastery_Guide.pdf',
                'file_type': 'application/pdf',
                'is_favorite': True,
                'revisit_status': 'to-revisit',
                'created_offset': timedelta(hours=2)
            },
            {
                'title': 'Python Programming Guide',
                'content_type': 'document',
                'storage_type': 'stored',
                'category': categories['coding'],
                'tags': ['python', 'oop', 'design-patterns', 'clean-code'],
                'description': 'In-depth reference manual on Python decorators, generators, context managers, dunder protocols, and asyncio cooperative concurrency.',
                'file_path': pdf_python,
                'file_name': 'Python_Programming_Guide.pdf',
                'file_type': 'application/pdf',
                'is_favorite': False,
                'revisit_status': 'in-progress',
                'created_offset': timedelta(days=1, hours=3)
            },
            {
                'title': 'Project Documentation',
                'content_type': 'document',
                'storage_type': 'stored',
                'category': categories['projects'],
                'tags': ['architecture', 'documentation', 'api', 'django'],
                'description': 'Comprehensive specification document detailing the RESTful API endpoints, relational entity schemas, security policies, and deployment pipeline for DigitalVault.',
                'file_path': pdf_arch,
                'file_name': 'DigitalVault_Architecture_Spec.pdf',
                'file_type': 'application/pdf',
                'is_favorite': True,
                'revisit_status': 'revisited',
                'created_offset': timedelta(days=2)
            },

            # --- 3 Notes ---
            {
                'title': 'Spring Boot Learning Notes',
                'content_type': 'note',
                'storage_type': 'stored',
                'category': categories['coding'],
                'tags': ['spring-boot', 'java', 'backend', 'microservices'],
                'description': 'Personal study notes breaking down Spring Boot core architecture, essential annotations, and database transaction boundaries.',
                'note_body': """# Spring Boot Core Architecture & Annotations

## 1. Core Component Stereotypes
- **@RestController**: Combines `@Controller` and `@ResponseBody`. Converts return types into JSON responses automatically using Jackson.
- **@Service**: Encapsulates core business logic. Keeps controllers lightweight and decoupled.
- **@Repository**: Encapsulates persistence logic and translates database vendor exceptions into Spring's unified DataAccessException hierarchy.
- **@Transactional**: Manages database transaction boundaries with automatic commit or rollback on RuntimeException.

## 2. Request Handling Patterns
Adhere strictly to RESTful semantic HTTP verbs:
- `GET /api/v1/resources`: Retrieve collection or filtered subset
- `POST /api/v1/resources`: Create new resource (HTTP 201 Created)
- `PATCH /api/v1/resources/{id}`: Partial update for modified fields
- `DELETE /api/v1/resources/{id}`: Remove resource (HTTP 204 No Content)""",
                'is_favorite': True,
                'revisit_status': 'in-progress',
                'created_offset': timedelta(days=3)
            },
            {
                'title': 'System Design Primer',
                'content_type': 'note',
                'storage_type': 'stored',
                'category': categories['career'],
                'tags': ['system-design', 'distributed-systems', 'caching', 'scalability'],
                'description': 'Structured study notes analyzing horizontal scaling, cache-aside vs write-through patterns, Redis clusters, and CAP theorem trade-offs.',
                'note_body': """# System Design Architecture & Scalability Fundamentals

## 1. Horizontal vs Vertical Scaling
- **Vertical (Scale Up)**: Adding more RAM and CPU to a single host. Reaches hardware limits and creates a Single Point of Failure (SPOF).
- **Horizontal (Scale Out)**: Distributing load across a pool of stateless instances behind reverse proxies (Nginx / HAProxy / ALB).

## 2. Distributed Caching Strategies
- **Cache-Aside (Lazy Loading)**: Application queries Redis first. On miss, queries DB, writes to cache, and returns.
- **Write-Through**: Write to cache and DB simultaneously. Eliminates stale reads at the cost of higher write latency.
- **Write-Behind**: Writes to cache immediately and asynchronously flushes batches to database storage.

## 3. CAP Theorem Trade-Offs
- In any distributed data store, you can only guarantee two out of Consistency, Availability, and Partition Tolerance.""",
                'is_favorite': True,
                'revisit_status': 'to-revisit',
                'created_offset': timedelta(days=4)
            },
            {
                'title': 'Interview Preparation Notes',
                'content_type': 'note',
                'storage_type': 'stored',
                'category': categories['career'],
                'tags': ['interview-prep', 'dsa', 'behavioral', 'star-method'],
                'description': 'Essential cheat sheet for technical rounds: top algorithmic patterns (two pointers, sliding window, topological sort) and STAR behavioral answers.',
                'note_body': """# Technical Interview Mastery Framework

## 1. High-Frequency Coding Patterns
- **Sliding Window**: Optimal for subarray problems with continuous criteria (e.g. max sum subarray of size K).
- **Two Pointers**: Used on sorted arrays for meeting in the middle or cycle detection (Fast & Slow pointer).
- **Topological Sort**: Kahn's algorithm for dependency resolution (course schedules, build systems).
- **Binary Search on Answer**: Optimization problems where monotonicity holds.

## 2. STAR Behavioral Response Formula
- **Situation**: Context, project background, and constraints.
- **Task**: The specific problem you were responsible for solving.
- **Action**: The technical architecture, decisions, and collaboration you led.
- **Result**: Quantifiable business impact and metrics achieved.""",
                'is_favorite': False,
                'revisit_status': 'to-revisit',
                'created_offset': timedelta(days=5)
            },

            # --- 3 Videos ---
            {
                'title': 'Web Development Tutorial',
                'content_type': 'video',
                'storage_type': 'external',
                'category': categories['coding'],
                'tags': ['web-dev', 'javascript', 'css', 'frontend', 'spa'],
                'url': 'https://www.youtube.com/watch?v=nu_pCVPKzTk',
                'platform': 'YouTube',
                'resource_type': 'Video Tutorial',
                'why_saved': 'Excellent walkthrough of modern responsive layout techniques, component state management, and asynchronous REST integration.',
                'description': 'Complete video guide explaining modern CSS Grid, Flexbox, responsive design tokens, and modular vanilla JavaScript single page applications.',
                'is_favorite': False,
                'revisit_status': 'to-revisit',
                'created_offset': timedelta(days=6)
            },
            {
                'title': 'Python Django Tutorial',
                'content_type': 'video',
                'storage_type': 'external',
                'category': categories['coding'],
                'tags': ['python', 'django', 'drf', 'api', 'tutorial'],
                'url': 'https://www.youtube.com/watch?v=F5mRW0jo-U4',
                'platform': 'YouTube',
                'resource_type': 'Video Tutorial',
                'why_saved': 'Key reference for ModelViewSets, authentication tokens, serializer validation, and query optimization.',
                'description': 'Hands-on video guide to building secure, scalable REST APIs using Django REST Framework, serializers, and token auth.',
                'is_favorite': True,
                'revisit_status': 'revisited',
                'created_offset': timedelta(days=7)
            },
            {
                'title': 'Database Management Tutorial',
                'content_type': 'video',
                'storage_type': 'external',
                'category': categories['study'],
                'tags': ['database', 'sql', 'indexing', 'performance'],
                'url': 'https://www.youtube.com/watch?v=HXV3zeQKqGY',
                'platform': 'YouTube',
                'resource_type': 'Video Tutorial',
                'why_saved': 'Covers B-tree indexes, execution plans, join algorithms, and normalization vs denormalization.',
                'description': 'Practical walkthrough on relational schema optimization, query execution plan analysis, index selection, and ACID transactions.',
                'is_favorite': False,
                'revisit_status': 'in-progress',
                'created_offset': timedelta(days=8)
            },

            # --- 3 Links and Articles ---
            {
                'title': 'Official Documentation',
                'content_type': 'link',
                'storage_type': 'external',
                'category': categories['coding'],
                'tags': ['django', 'drf', 'documentation', 'python'],
                'url': 'https://www.django-rest-framework.org/',
                'platform': 'Django REST Framework',
                'resource_type': 'Documentation',
                'why_saved': 'Primary reference for ViewSets, Routers, custom permissions, and authentication classes.',
                'description': 'Comprehensive official guides and API reference for building web APIs with Django REST Framework.',
                'is_favorite': True,
                'revisit_status': 'in-progress',
                'created_offset': timedelta(days=9)
            },
            {
                'title': 'Developer Resources',
                'content_type': 'link',
                'storage_type': 'external',
                'category': categories['study'],
                'tags': ['javascript', 'web-apis', 'mdn', 'reference'],
                'url': 'https://developer.mozilla.org/en-US/docs/Web/JavaScript',
                'platform': 'MDN Web Docs',
                'resource_type': 'Developer Resource',
                'why_saved': 'Authoritative resource for ES6+ features, Fetch API, DOM manipulation, and asynchronous programming.',
                'description': 'Essential developer documentation covering JavaScript syntax, DOM manipulation, promises, and modern browser standards.',
                'is_favorite': False,
                'revisit_status': 'revisited',
                'created_offset': timedelta(days=10)
            },
            {
                'title': 'Useful Technical Articles',
                'content_type': 'link',
                'storage_type': 'external',
                'category': categories['career'],
                'tags': ['system-design', 'architecture', 'data-systems', 'distributed'],
                'url': 'https://martin.kleppmann.com/2017/03/27/designing-data-intensive-applications.html',
                'platform': 'Technical Blog',
                'resource_type': 'Technical Article',
                'why_saved': 'Key principles of reliability, scalability, and maintainability in distributed data architectures.',
                'description': 'An insightful breakdown of data systems, replication models, partition strategies, and consensus algorithms.',
                'is_favorite': False,
                'revisit_status': 'to-revisit',
                'created_offset': timedelta(days=11)
            },

            # --- 3 Images ---
            {
                'title': 'UI Design Inspiration',
                'content_type': 'image',
                'storage_type': 'stored',
                'category': categories['design'],
                'tags': ['ui-design', 'dashboard', 'figma', 'design-tokens'],
                'description': 'High-fidelity UI mockup illustrating modern dashboard layout, subtle shadows, harmonious color tokens, and clean typography.',
                'file_path': img_ui,
                'file_name': 'ui_design_inspiration.png',
                'file_type': 'image/png',
                'is_favorite': True,
                'revisit_status': 'revisited',
                'created_offset': timedelta(days=12)
            },
            {
                'title': 'Cloud Architecture Diagram',
                'content_type': 'image',
                'storage_type': 'stored',
                'category': categories['projects'],
                'tags': ['cloud', 'aws', 'architecture', 'vpc', 'devops'],
                'description': 'Detailed topology diagram showing multi-AZ VPC layout, public and private subnets, application load balancers, and database replication.',
                'file_path': img_cloud,
                'file_name': 'cloud_architecture_diagram.png',
                'file_type': 'image/png',
                'is_favorite': False,
                'revisit_status': 'to-revisit',
                'created_offset': timedelta(days=13)
            },
            {
                'title': 'Technology Project Illustrations',
                'content_type': 'image',
                'storage_type': 'stored',
                'category': categories['projects'],
                'tags': ['illustration', 'system-flow', 'architecture', 'full-stack'],
                'description': 'Visual illustration depicting the interaction flow between the client-side SPA, REST API controllers, SQLite persistence layer, and media storage.',
                'file_path': img_flow,
                'file_name': 'digitalvault_fullstack_flow.png',
                'file_type': 'image/png',
                'is_favorite': True,
                'revisit_status': 'in-progress',
                'created_offset': timedelta(days=14)
            }
        ]

        created_count = 0
        updated_count = 0

        for item_data in sample_items:
            title = item_data['title']
            existing = Content.objects.filter(user=user, title=title).first()

            relative_file = None
            file_size = None
            if item_data.get('file_path'):
                fp = item_data['file_path']
                relative_file = f"content/user_{user.id}/{os.path.basename(fp)}"
                if os.path.exists(fp):
                    file_size = os.path.getsize(fp)

            item_created_at = now - item_data['created_offset']

            if existing:
                # Update metadata if needed without duplicating
                existing.category = item_data['category']
                existing.content_type = item_data['content_type']
                existing.storage_type = item_data['storage_type']
                existing.description = item_data['description']
                if item_data.get('url'):
                    existing.url = item_data['url']
                if item_data.get('note_body'):
                    existing.note_body = item_data['note_body']
                if item_data.get('platform'):
                    existing.platform = item_data['platform']
                if item_data.get('resource_type'):
                    existing.resource_type = item_data['resource_type']
                if item_data.get('why_saved'):
                    existing.why_saved = item_data['why_saved']
                if relative_file:
                    existing.file.name = relative_file
                    existing.file_name = item_data.get('file_name', os.path.basename(relative_file))
                    existing.file_size = file_size
                    existing.file_type = item_data.get('file_type', '')
                existing.is_favorite = item_data['is_favorite']
                existing.revisit_status = item_data['revisit_status']
                existing.save()

                # Add tags
                for tag_name in item_data.get('tags', []):
                    tag, _ = Tag.objects.get_or_create(user=user, name=tag_name.lower().strip())
                    existing.tags.add(tag)

                Content.objects.filter(pk=existing.pk).update(created_at=item_created_at)
                updated_count += 1
            else:
                new_item = Content(
                    user=user,
                    category=item_data['category'],
                    title=title,
                    content_type=item_data['content_type'],
                    storage_type=item_data['storage_type'],
                    description=item_data['description'],
                    url=item_data.get('url'),
                    note_body=item_data.get('note_body'),
                    platform=item_data.get('platform', ''),
                    resource_type=item_data.get('resource_type', ''),
                    why_saved=item_data.get('why_saved', ''),
                    is_favorite=item_data['is_favorite'],
                    revisit_status=item_data['revisit_status'],
                    file_name=item_data.get('file_name', '') if relative_file else '',
                    file_size=file_size if relative_file else None,
                    file_type=item_data.get('file_type', '') if relative_file else ''
                )
                if relative_file:
                    new_item.file.name = relative_file
                new_item.save()

                # Associate tags
                for tag_name in item_data.get('tags', []):
                    tag, _ = Tag.objects.get_or_create(user=user, name=tag_name.lower().strip())
                    new_item.tags.add(tag)

                # Set backdated creation time for realistic timeline
                Content.objects.filter(pk=new_item.pk).update(created_at=item_created_at)
                created_count += 1

        total_items = Content.objects.filter(user=user).count()
        self.stdout.write(
            self.style.SUCCESS(
                f"Seeding completed! Created: {created_count}, Updated: {updated_count}. Total content for user '{user.username}': {total_items} items."
            )
        )
