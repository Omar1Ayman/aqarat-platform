from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from cms.models import Post
from properties.models import Project


class StaticSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.6

    def items(self):
        return ["core:home", "properties:list", "finder", "compare", "calculators",
                "cms:blog", "core:about", "core:financing", "core:faq"]

    def location(self, item):
        return reverse(item)


class ProjectSitemap(Sitemap):
    changefreq = "daily"
    priority = 0.9

    def items(self):
        return Project.public.all()

    def lastmod(self, obj):
        return obj.created_at


class PostSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.5

    def items(self):
        return Post.objects.filter(is_published=True)

    def lastmod(self, obj):
        return obj.published_at
