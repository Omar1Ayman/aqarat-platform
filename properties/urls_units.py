from django.urls import path

from . import views

urlpatterns = [
    path("", views.smart_finder, name="finder"),
    path("inquiry/", views.finder_inquiry, name="finder_inquiry"),
    path("<int:pk>/", views.unit_detail, name="unit_detail"),
    path("<int:pk>/quote/", views.unit_quote, name="unit_quote"),
]
