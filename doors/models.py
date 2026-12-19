import os
import re
import uuid
from decimal import Decimal, ROUND_HALF_UP

from django.db import models #importing models from django.db
from django.utils.text import slugify
from django.templatetags.static import static
from django.urls import reverse #importing reverse from django.urls

# Pricing rules: the server is the single source of truth, the browser only mirrors them
MIN_BILLABLE_SQFT = Decimal('16')   # doors smaller than this are billed as 16 sq.ft
MIN_DIMENSION_IN = Decimal('12')    # smallest accepted height/width, inches
MAX_DIMENSION_IN = Decimal('120')   # largest accepted height/width, inches

def _random_name(folder, filename):
    """Unguessable storage name; keeps only a short, safe file extension."""
    ext = os.path.splitext(filename or '')[1].lower()
    if not re.fullmatch(r'\.[a-z0-9]{1,5}', ext):
        ext = ''
    return f'{folder}/{uuid.uuid4().hex}{ext}'


def door_image_path(instance, filename):
    return _random_name('doors', filename)


def preview_house_path(instance, filename):
    return _random_name('previews/house', filename)


def preview_result_path(instance, filename):
    return _random_name('previews/result', filename)


_TOKEN_RE = re.compile(r'[A-Za-z0-9_-]{1,40}')


class DoorQuerySet(models.QuerySet):
    """Exact-token filters for the comma-separated multi-value columns.

    ``category__icontains='office'`` also matches a future key such as
    'home_office'. These filters match whole comma-separated tokens only
    (spaces around commas are tolerated for rows typed in the Django admin).
    """

    def _has_token(self, field, token):
        if not _TOKEN_RE.fullmatch(token or ''):
            return self.none()
        return self.filter(**{f'{field}__iregex': rf'(^|,)\s*{re.escape(token)}\s*(,|$)'})

    def in_category(self, key):
        return self._has_token('category', key)

    def with_finish(self, key):
        return self._has_token('finish_type', key)


class Door(models.Model): 
    # Category choices for the door
    CATEGORY_CHOICES = [
        ('main_entrance', 'Main Entrance'),
        ('bedroom', 'Bedroom'),
        ('bathroom', 'Bathroom'),
        ('office', 'Office'),
        ('commercial', 'Commercial'),
        ('pooja', 'Pooja Room Door'),
    ]

    # Material choices for the door
    MATERIAL_CHOICES = [
        ('hard_wood', 'Hard Wood'),
        ('engineered_wood', 'Engineered Wood'),
        ('steel', 'Steel'),
        ('glass', 'Glass & Wood'),
        ('fiber', 'Fiber'),
        ('pvc', 'PVC'),
        ('aluminium', 'Aluminium'),
    ]

    # Height choices for the door
    HEIGHT_CHOICES = [
        ('72',  '72"'),
        ('75',  '75"'),
        ('78',  '78"'),
        ('81',  '81"'),
        ('84',  '84"'),
        ('custom', 'Custom'),
    ]

    # Width choices for the door
    WIDTH_CHOICES = [
        ('26',  '26"'),
        ('28',  '28"'),
        ('30',  '30"'),
        ('32',  '32"'),
        ('34',  '34"'),
        ('36',  '36"'),
        ('custom', 'Custom'),
    ]

    # Thickness choices for the door
    THICKNESS_CHOICES = [
        ('30', '30 mm'),
        ('32', '32 mm'),
        ('33', '33 mm'),
        ('35', '35 mm'),
        ('38', '38 mm'),
        ('40', '40 mm'),
        ('45', '45 mm'),
    ]

    # SFT rate choices for the door
    SFT_RATE_CHOICES = [
        ('270', '₹270 per sq.ft'),
        ('300', '₹300 per sq.ft'),
        ('325', '₹325 per sq.ft'),
        ('custom', 'Custom / On Request'),
    ]

    # Finish choices for the door
    FINISH_CHOICES = [
        ('matte', 'Matte'),
        ('gloss', 'Gloss'),
        ('satin', 'Satin'),
        ('textured', 'Textured'),
        ('natural', 'Natural Wood'),
        ('lacquered', 'Lacquered'),
    ]

    objects = DoorQuerySet.as_manager()

    # URL slug derived from the name on every save (the pk is the real identity,
    # so old links keep working and redirect to the current slug).
    slug        = models.SlugField(max_length=220, blank=True, editable=False)

    # Name of the door
    name        = models.CharField(max_length=200)
    # Category of the door
    category    = models.CharField(max_length=200, help_text='One or more categories, comma-separated')
    # Material of the door
    material    = models.CharField(max_length=50, choices=MATERIAL_CHOICES)
    # Description of the door
    description = models.TextField()

    height    = models.CharField(max_length=200, help_text='One or more heights, comma-separated')
    width     = models.CharField(max_length=200, help_text='One or more widths, comma-separated')
    thickness = models.CharField(max_length=200, help_text='One or more thicknesses, comma-separated')

    finish_type = models.CharField(
        max_length=200,
        help_text="One or more finishes, comma-separated (e.g. matte,gloss)"
    )

    # FIX: Single price field for Pooja Room doors (no min/max range)
    price_min = models.PositiveIntegerField(
        null=True, blank=True,
        help_text="Pooja Room doors only — price in ₹"
    )
    price_max = models.PositiveIntegerField(
        null=True, blank=True,
        help_text="Deprecated — no longer used. Kept for data migration only."
    )

    # Sq.ft rate — all non-Pooja doors (optional, not required)
    sft_rate = models.CharField(
        max_length=20, choices=SFT_RATE_CHOICES, blank=True, null=True,
        help_text="Rate per sq.ft — for all doors except Pooja Room"
    )

    # Main image of the door
    image_main  = models.ImageField(upload_to=door_image_path)
    # Second image of the door
    image_2     = models.ImageField(upload_to=door_image_path, blank=True, null=True)
    # Third image of the door
    image_3     = models.ImageField(upload_to=door_image_path, blank=True, null=True)
    # Fourth image of the door
    image_4     = models.ImageField(upload_to=door_image_path, blank=True, null=True)
    features    = models.TextField(help_text="One feature per line", blank=True)
    is_featured = models.BooleanField(default=False)
    # Created at date and time
    created_at  = models.DateTimeField(auto_now_add=True)
    # Updated at date and time
    updated_at  = models.DateTimeField(auto_now=True)

    class Meta: # Meta class for the door
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['is_featured', '-created_at'], name='door_featured_created_idx'),
            models.Index(fields=['material'], name='door_material_idx'),
        ]

    def __str__(self): # String representation of the door
        return self.name

    def make_slug(self):
        return slugify(self.name)[:200] or 'door'

    def save(self, *args, **kwargs):
        self.slug = self.make_slug()
        update_fields = kwargs.get('update_fields')
        if update_fields is not None and 'slug' not in update_fields:
            kwargs['update_fields'] = [*update_fields, 'slug']
        super().save(*args, **kwargs)

    def get_absolute_url(self): # Canonical URL: /door/<pk>/<slug>/
        return reverse('door_detail_slug', args=[self.pk, self.slug or self.make_slug()])

    def get_features_list(self):
        return [f.strip() for f in self.features.splitlines() if f.strip()]

    def is_pooja(self):
        # Support both single 'pooja' and comma-separated containing 'pooja'
        return 'pooja' in [c.strip() for c in self.category.split(',')]

    def get_category_list(self): # List of categories
        return [c.strip() for c in self.category.split(',') if c.strip()]

    def get_category_display(self): # Display category
        cat_map = dict(self.CATEGORY_CHOICES)
        labels = [cat_map.get(c, c.title()) for c in self.get_category_list()]
        return ', '.join(labels) if labels else '\u2014'

    def get_category_display_list(self): # List of categories
        cat_map = dict(self.CATEGORY_CHOICES)
        return [cat_map.get(c, c.title()) for c in self.get_category_list()]

    def estimate_price(self, height_in, width_in):
        """
        Per-sq.ft estimate for a requested size (inches).

        Returns None when no per-sq.ft price applies (Pooja Room doors, doors
        with a custom or missing rate). Raises ValueError for sizes outside the
        supported range. Uses Decimal so money is never subject to float error.
        """
        if self.is_pooja() or not self.sft_rate or self.sft_rate == 'custom':
            return None
        height, width = Decimal(str(height_in)), Decimal(str(width_in))
        if not (MIN_DIMENSION_IN <= height <= MAX_DIMENSION_IN
                and MIN_DIMENSION_IN <= width <= MAX_DIMENSION_IN):
            raise ValueError('Door size is outside the supported range.')
        raw = height * width / Decimal(144)
        billable = max(raw, MIN_BILLABLE_SQFT)
        rate = Decimal(self.sft_rate)
        return {
            'raw_sqft': raw.quantize(Decimal('0.01')),
            'billable_sqft': billable.quantize(Decimal('0.01')),
            'rate': rate,
            'price': int((billable * rate).quantize(Decimal('1'), rounding=ROUND_HALF_UP)),
            'min_applied': raw < MIN_BILLABLE_SQFT,
        }

    def get_height_list(self): # List of heights
        return [h.strip() for h in self.height.split(',') if h.strip()]

    def get_height_display(self): # Display height
        h_map = dict(self.HEIGHT_CHOICES)
        labels = [h_map.get(h, h + '"') for h in self.get_height_list()]
        return ', '.join(labels) if labels else '\u2014'

    def get_height_display_list(self):
        # Returns list of (label, is_custom) tuples
        h_map = dict(self.HEIGHT_CHOICES)
        return [(h_map.get(h, h + '"'), h == 'custom') for h in self.get_height_list()]

    def get_width_list(self): # List of widths
        return [w.strip() for w in self.width.split(',') if w.strip()]

    def get_width_display(self): # Display width
        w_map = dict(self.WIDTH_CHOICES)
        labels = [w_map.get(w, w + '"') for w in self.get_width_list()]
        return ', '.join(labels) if labels else '\u2014'

    def get_width_display_list(self):  
        # Returns list of (label, is_custom) tuples
        w_map = dict(self.WIDTH_CHOICES)
        return [(w_map.get(w, w + '"'), w == 'custom') for w in self.get_width_list()]

    def get_thickness_list(self): # List of thicknesses
        return [t.strip() for t in self.thickness.split(',') if t.strip()]

    def get_thickness_display(self): # Display thickness
        t_map = dict(self.THICKNESS_CHOICES)
        labels = [t_map.get(t, t + ' mm') for t in self.get_thickness_list()]
        return ', '.join(labels) if labels else '\u2014'

    def get_thickness_display_list(self): # List of thicknesses
        t_map = dict(self.THICKNESS_CHOICES)
        return [t_map.get(t, t + ' mm') for t in self.get_thickness_list()]

    def get_price_display(self): # Display price
        """
        Pooja doors  → single fixed ₹ price
        Other doors  → rate per sq.ft (optional)
        """
        if self.is_pooja():
            if self.price_min:
                return f"₹{self.price_min:,}"
            return "Price on request"
        # Non-pooja
        if self.sft_rate and self.sft_rate != 'custom':
            return f"₹{self.sft_rate} / sq.ft"
        return "Price on request"

    def get_finish_list(self): # List of finishes
        return [f.strip() for f in self.finish_type.split(',') if f.strip()]

    def get_finish_display(self): # Display finish
        finish_map = dict(self.FINISH_CHOICES)
        labels = [finish_map.get(f, f.title()) for f in self.get_finish_list()]
        return ' & '.join(labels) if labels else '—'

    def get_finish_display_list(self): # List of finishes
        finish_map = dict(self.FINISH_CHOICES)
        return [finish_map.get(f, f.title()) for f in self.get_finish_list()]

    # Alias used in door_detail.html specs table
    def get_finish_type_display(self): # Display finish type
        return self.get_finish_display()

    @property
    def main_image_url(self):
        """URL of the main photo. Never raises: a door whose main photo is
        missing shows the site logo instead of crashing the public pages."""
        if self.image_main:
            return self.image_main.url
        return static('image/logo.png')

    def get_all_images(self): # List of images
        images = [self.image_main] if self.image_main else []
        for img in [self.image_2, self.image_3, self.image_4]:
            if img:
                images.append(img)
        return images


class Inquiry(models.Model):
    # Status choices for the inquiry
    STATUS_CHOICES = [
        ('new',       'New'),
        ('contacted', 'Contacted'),
        ('quoted',    'Quoted'),
        ('closed',    'Closed'),
    ]
    # Door of the inquiry
    door     = models.ForeignKey(Door, on_delete=models.SET_NULL, null=True, blank=True, related_name='inquiries')
    # Name of the inquiry
    name     = models.CharField(max_length=100)
    # Phone number of the inquiry
    phone    = models.CharField(max_length=15)
    # Email of the inquiry
    email    = models.EmailField(blank=True)
    # Location of the inquiry
    location = models.CharField(max_length=200, blank=True)
    # Message of the inquiry
    message  = models.TextField()
    # Status of the inquiry
    status   = models.CharField(max_length=20, choices=STATUS_CHOICES, default='new')
    # Created at date and time
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta: # Meta class for the inquiry
        ordering = ['-created_at']
        verbose_name_plural = 'Inquiries'
        indexes = [
            models.Index(fields=['status', '-created_at'], name='inquiry_status_created_idx'),
        ]

    def __str__(self):
        door_name = self.door.name if self.door else "General"
        return f"{self.name} — {door_name} ({self.created_at.strftime('%d %b %Y')})"


class DoorPreview(models.Model):
    # Door of the preview
    door          = models.ForeignKey(Door, on_delete=models.CASCADE, related_name='previews')
    # House image of the preview
    house_image   = models.ImageField(upload_to=preview_house_path)
    # Preview image of the preview
    preview_image = models.ImageField(upload_to=preview_result_path, blank=True, null=True)
    # Created at date and time
    created_at    = models.DateTimeField(auto_now_add=True)

    def __str__(self): # String representation of the preview
        return f"Preview: {self.door.name} — {self.created_at.strftime('%d %b %Y')}"
