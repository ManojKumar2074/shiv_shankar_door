# ============================================================
# SHIV SHANKAR DOOR — doors/views.py
# Public-facing views: home, gallery, door detail, AI preview,
# about, and contact pages.
# ============================================================

import logging
import threading
from urllib.parse import quote

from django.conf import settings
from django.contrib import messages
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import render, get_object_or_404, redirect
from django.urls import reverse

from core import ratelimit

from .models import Door, Inquiry, DoorPreview, MIN_BILLABLE_SQFT
from .forms import InquiryForm, ContactForm, PreviewRequestForm
from .services.preview import process_door_preview
from .services.retention import purge_expired_previews

logger = logging.getLogger(__name__)

# Only ONE preview is composited at a time per worker process. Each one can
# need a few hundred MB, so unbounded concurrency could exhaust a small
# instance. Other requests wait briefly, then get a friendly "busy" message.
_PREVIEW_SLOT = threading.BoundedSemaphore(1)


def _limit(scope):
    return settings.RATE_LIMITS[scope]


def _notify_new_inquiry(inquiry):
    """Email the owner about a new inquiry. Never raises: a mail outage must not
    lose the lead or break the page. Does nothing unless email is configured."""
    if not settings.EMAIL_HOST:
        return
    recipient = settings.INQUIRY_NOTIFY_EMAIL or settings.BUSINESS_EMAIL
    if not recipient:
        return
    clean = lambda text: ' '.join(str(text).split())
    try:
        send_mail(
            subject=clean(f'New inquiry from {inquiry.name}')[:150],
            message=(
                f'Name: {inquiry.name}\n'
                f'Phone: {inquiry.phone}\n'
                f'Email: {inquiry.email or "-"}\n'
                f'Location: {inquiry.location or "-"}\n'
                f'Door: {inquiry.door.name if inquiry.door else "General inquiry"}\n\n'
                f'{inquiry.message}\n'
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient],
            fail_silently=False,
        )
    except Exception:
        logger.exception('Could not send the new-inquiry email for inquiry pk=%s', inquiry.pk)


# ── Home Page ─────────────────────────────────────────────────────────────────
def home(request):
    """
    Renders the homepage with:
    - Featured doors (marked is_featured=True, max 6)
    - Latest doors (most recently added, max 8)
    - Category grid with door count and thumbnail per category
    - Total door count for the hero stats section
    """
    featured_doors = Door.objects.filter(is_featured=True)[:6]
    latest_doors   = Door.objects.all()[:8]

    # One query for the whole category grid (was two per category). Newest
    # first, so the first door seen for a category is its thumbnail.
    counts, thumbs = {}, {}
    for door in Door.objects.only('category', 'image_main'):
        for key in door.get_category_list():
            counts[key] = counts.get(key, 0) + 1
            thumbs.setdefault(key, door.image_main)

    category_data = [
        {'key': key, 'label': label, 'count': counts[key], 'image': thumbs[key]}
        for key, label in Door.CATEGORY_CHOICES
        if counts.get(key)
    ]

    context = {
        'featured_doors':    featured_doors,
        'latest_doors':      latest_doors,
        'category_data':     category_data,
        'total_doors':       Door.objects.count(),
    }
    return render(request, 'doors/home.html', context)


# ── Gallery Page ──────────────────────────────────────────────────────────────
def gallery(request):
    """
    Renders the door collection gallery with filtering and pagination.

    Filters supported (via GET params):
    - category : exact category key (a door can belong to several)
    - material : exact match on material field
    - finish   : exact finish key
    - search   : searches door name and description
    - price_max: Pooja doors with a fixed price at or below this amount.
                 Doors priced per sq.ft have no fixed price and always stay.

    Results are paginated — 12 doors per page.
    """
    doors = Door.objects.all()

    category  = request.GET.get('category', '')
    material  = request.GET.get('material', '')
    finish    = request.GET.get('finish', '')
    search    = request.GET.get('search', '').strip()[:100]
    price_max = request.GET.get('price_max', '')

    if category:
        doors = doors.in_category(category)
    if material:
        doors = doors.filter(material=material)
    if finish:
        doors = doors.with_finish(finish)
    if search:
        doors = doors.filter(
            Q(name__icontains=search) | Q(description__icontains=search)
        )
    if price_max:
        try:
            limit_value = int(price_max)
        except ValueError:
            limit_value = None       # Ignore invalid price_max values
        if limit_value is not None and 0 <= limit_value <= 100_000_000:
            doors = doors.filter(
                Q(price_min__lte=limit_value) | Q(price_min__isnull=True)
            )

    paginator  = Paginator(doors, 12)
    page       = request.GET.get('page', 1)
    doors_page = paginator.get_page(page)

    # Build a reusable querystring containing every active GET filter EXCEPT
    # 'page', so any filter is automatically preserved across pagination links.
    querydict = request.GET.copy()
    querydict.pop('page', None)
    querystring = querydict.urlencode()

    context = {
        'doors':            doors_page,
        'total_results':    paginator.count,
        'categories':       Door.CATEGORY_CHOICES,
        'materials':        Door.MATERIAL_CHOICES,
        'finishes':         Door.FINISH_CHOICES,
        'current_category': category,
        'current_category_label': dict(Door.CATEGORY_CHOICES).get(category, ''),
        'current_material': material,
        'current_finish':   finish,
        'current_search':   search,
        'current_price_max': price_max,
        'querystring':      querystring,
    }
    return render(request, 'doors/gallery.html', context)


# ── Door Detail Page ──────────────────────────────────────────────────────────
def door_detail(request, pk, slug=None):
    """
    Renders the detail page for a single door.

    - Shows all door specs, images, price calculator
    - Handles inquiry form submission (POST), rate limited per client IP
    - Shows related doors from the same category (max 4)
    - Generates a pre-filled WhatsApp message URL
    """
    door = get_object_or_404(Door, pk=pk)

    # One canonical URL per door: /door/<pk>/<slug>/. Old pk-only links and
    # stale slugs (after a rename) redirect there permanently.
    if request.method == 'GET' and slug != door.slug:
        target = door.get_absolute_url()
        if request.META.get('QUERY_STRING'):
            target += '?' + request.META['QUERY_STRING']
        return redirect(target, permanent=True)

    first_cats = door.get_category_list()
    related_doors = (
        Door.objects.in_category(first_cats[0]).exclude(pk=pk)[:4]
        if first_cats
        else Door.objects.exclude(pk=pk)[:4]
    )

    status = 200
    if request.method == 'POST':
        form = InquiryForm(request.POST)
        ip = ratelimit.client_ip(request)
        limit, window = _limit('inquiry')
        if ratelimit.is_limited('inquiry', ip, limit, window):
            messages.error(
                request,
                'Too many inquiries were sent from your network. '
                'Please try again later or contact us on WhatsApp.',
            )
            status = 429
        elif form.is_valid():
            if form.cleaned_data.get('website'):
                logger.info('Honeypot filled on door inquiry from ip=%s; dropped', ip)
            else:
                inquiry = form.save(commit=False)
                inquiry.door = door
                # Re-price the requested size on the server. Any price the browser
                # might send is ignored; only the size is used.
                height = form.cleaned_data.get('size_height')
                width = form.cleaned_data.get('size_width')
                if height and width:
                    estimate = door.estimate_price(height, width)
                    if estimate:
                        inquiry.message += (
                            f"\n\n[Requested size: {height:g} x {width:g} in | estimate "
                            f"\u20b9{estimate['price']:,} = {estimate['billable_sqft']} sq.ft "
                            f"x \u20b9{estimate['rate']}/sq.ft]"
                        )
                inquiry.save()
                ratelimit.record('inquiry', ip)
                _notify_new_inquiry(inquiry)
            messages.success(
                request,
                'Your inquiry has been received. We will contact you within 24 hours.'
            )
            return redirect(f"{door.get_absolute_url()}#inquiryForm")
    else:
        form = InquiryForm()

    whatsapp_msg = f"Hello, I'm interested in {door.name}. Please provide more details."
    whatsapp_url = (
        f"https://wa.me/{getattr(settings, 'WHATSAPP_NUMBER', '')}"
        f"?text={quote(whatsapp_msg)}"
    )

    share_image = door.main_image_url
    if share_image.startswith('/'):
        share_image = request.build_absolute_uri(share_image)
    canonical = request.build_absolute_uri(door.get_absolute_url())
    product_schema = {
        '@context': 'https://schema.org',
        '@type': 'Product',
        'name': door.name,
        'description': ' '.join(door.description.split())[:300],
        'image': [share_image],
        'url': canonical,
        'category': door.get_category_display(),
        'material': door.get_material_display(),
        'brand': {'@type': 'Brand', 'name': 'Shiv Shankar Door'},
    }
    if door.price_min:
        # Only doors with a fixed price (Pooja doors) can carry a machine-readable
        # offer; per-sq.ft doors are priced by size, so no offer is claimed.
        product_schema['offers'] = {
            '@type': 'Offer',
            'priceCurrency': 'INR',
            'price': str(door.price_min),
            'url': canonical,
        }

    context = {
        'door':          door,
        'share_image':   share_image,
        'product_schema': product_schema,
        'related_doors': related_doors,
        'form':          form,
        'whatsapp_url':  whatsapp_url,
        'images':        door.get_all_images(),  # Main + up to 3 extra images
        'min_billable_sqft': MIN_BILLABLE_SQFT,
    }
    return render(request, 'doors/door_detail.html', context, status=status)


# ── AI Door Preview Page ──────────────────────────────────────────────────────
def ai_preview(request):
    """
    Renders the AI preview tool page.

    Protections, in order: form validation (type, size, pixels), per-IP and
    site-wide rate limits, and a single-slot gate so only one image is composited
    at a time. Cleans up uploaded and generated files if processing fails.
    """
    doors = Door.objects.all()
    preview_result = None
    status = 200

    if request.method == 'POST':
        form = PreviewRequestForm(request.POST, request.FILES)

        if form.is_valid():
            ip = ratelimit.client_ip(request)
            ip_limit, window = _limit('preview')
            global_limit, global_window = _limit('preview-global')

            if (ratelimit.is_limited('preview', ip, ip_limit, window)
                    or ratelimit.is_limited('preview-global', 'all', global_limit, global_window)):
                logger.warning('AI preview rate limit hit for ip=%s', ip)
                messages.error(
                    request,
                    'You have used the preview tool a lot recently. '
                    'Please try again in a little while.',
                )
                status = 429
            elif not _PREVIEW_SLOT.acquire(timeout=settings.PREVIEW_BUSY_WAIT_SECONDS):
                messages.error(
                    request,
                    'The preview tool is busy right now. Please try again in a minute.',
                )
                status = 503
            else:
                try:
                    ratelimit.record('preview', ip)
                    ratelimit.record('preview-global', 'all')
                    preview_result = _run_preview(request, form)
                finally:
                    _PREVIEW_SLOT.release()
                try:
                    purge_expired_previews()
                except Exception:
                    logger.exception('Expired-preview purge failed')
        else:
            for field_errors in form.errors.values():
                for error in field_errors:
                    messages.error(request, error)

    context = {
        'doors': doors,
        'preview_result': preview_result,
        'retention_days': settings.PREVIEW_RETENTION_DAYS,
    }

    return render(request, 'doors/ai_preview.html', context, status=status)


def _run_preview(request, form):
    """Save the upload, composite the door, and return the DoorPreview (or None)."""
    door = form.cleaned_data['door_id']
    rect = {
        'x': form.cleaned_data['rect_x'],
        'y': form.cleaned_data['rect_y'],
        'w': form.cleaned_data['rect_w'],
        'h': form.cleaned_data['rect_h'],
    }

    preview = DoorPreview(door=door, house_image=form.cleaned_data['house_image'])
    preview.save()
    preview_result = None

    try:
        result_path = process_door_preview(preview, rect)

        if result_path:
            preview.preview_image = result_path
            preview.save()
            preview_result = preview
        else:
            logger.warning('AI preview returned no result for door pk=%s', door.pk)
            messages.error(
                request,
                'Preview generation failed. Please try again with a clearer photo.',
            )
    except Exception:
        logger.exception('AI preview failed for door pk=%s', door.pk)
        messages.error(
            request,
            'Preview generation failed. Please try again with a clearer photo.',
        )

    if preview_result is None:
        if preview.preview_image:
            preview.preview_image.delete(save=False)
        preview.house_image.delete(save=False)
        preview.delete()

    return preview_result


# ── Contact Page ──────────────────────────────────────────────────────────────
def contact(request):
    """
    Renders the contact page with a general inquiry form.

    On POST: Saves a general Inquiry (no door linked) and redirects
             back to contact page with a success message. Rate limited per
             client IP; a hidden honeypot field silently drops simple bots.
    On GET : Shows the empty contact form.
    """
    status = 200
    if request.method == 'POST':
        form = ContactForm(request.POST)
        ip = ratelimit.client_ip(request)
        limit, window = _limit('inquiry')
        if ratelimit.is_limited('inquiry', ip, limit, window):
            messages.error(
                request,
                'Too many messages were sent from your network. '
                'Please try again later or contact us on WhatsApp.',
            )
            status = 429
        elif form.is_valid():
            if form.cleaned_data.get('website'):
                logger.info('Honeypot filled on contact form from ip=%s; dropped', ip)
            else:
                inquiry = Inquiry(
                    name    = form.cleaned_data['name'],
                    phone   = form.cleaned_data['phone'],
                    email   = form.cleaned_data.get('email', ''),
                    message = form.cleaned_data['message'],
                )
                inquiry.save()
                ratelimit.record('inquiry', ip)
                _notify_new_inquiry(inquiry)
            messages.success(
                request,
                'Thank you for reaching out. We will get back to you shortly.'
            )
            return redirect('contact')
    else:
        form = ContactForm()

    return render(request, 'doors/contact.html', {'form': form}, status=status)


# ── About Page ────────────────────────────────────────────────────────────────
def about(request):
    """Renders the static About / Our Story page."""
    return render(request, 'doors/about.html')
