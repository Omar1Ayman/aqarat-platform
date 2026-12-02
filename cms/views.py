from django.shortcuts import get_object_or_404, render

from .models import Post


def post_list(request):
    posts = Post.objects.filter(is_published=True)
    return render(request, "cms/blog_list.html", {"posts": posts})


def post_detail(request, slug):
    from core.views import jsonld_script

    post = get_object_or_404(Post, slug=slug, is_published=True)
    ld = jsonld_script([
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "الرئيسية", "item": request.build_absolute_uri("/")},
                {"@type": "ListItem", "position": 2, "name": "المدونة", "item": request.build_absolute_uri("/blog/")},
                {"@type": "ListItem", "position": 3, "name": post.title},
            ],
        },
        {
            "@context": "https://schema.org",
            "@type": "BlogPosting",
            "headline": post.title,
            "description": post.meta_description or post.excerpt,
            "datePublished": post.published_at.isoformat(),
            "inLanguage": "ar",
        },
    ])
    return render(request, "cms/blog_detail.html", {"post": post, "ld": ld})
