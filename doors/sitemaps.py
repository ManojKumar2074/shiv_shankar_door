from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from .models import Door


class StaticViewSitemap(Sitemap):
    changefreq = 'monthly'
    priority = 0.6

    PRIORITIES = {'home': 1.0, 'gallery': 0.9, 'ai_preview': 0.7}

    def items(self):
        return ['home', 'gallery', 'ai_preview', 'about', 'contact']

    def location(self, name):
        return reverse(name)

    def priority(self, name):
        return self.PRIORITIES.get(name, 0.6)


class DoorSitemap(Sitemap):
    changefreq = 'weekly'
    priority = 0.8

    def items(self):
        return Door.objects.all()
