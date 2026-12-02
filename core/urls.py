from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("about/", views.about, name="about"),
    path("faq/", views.faq, name="faq"),
    path("financing/", views.financing, name="financing"),
    path("contact/", views.contact, name="contact"),
    path("thanks/", views.thanks, name="thanks"),
    path("mfa/", views.mfa_challenge, name="mfa_challenge"),
    path("privacy/", views.privacy, name="privacy"),
    path("privacy/request/", views.privacy_request, name="privacy_request"),
    path("p/<slug:slug>/", views.page_detail, name="page"),
]
