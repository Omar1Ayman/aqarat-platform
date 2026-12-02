from django.urls import path

from . import views

app_name = "cms"

urlpatterns = [
    path("", views.post_list, name="blog"),
    path("<slug:slug>/", views.post_detail, name="post_detail"),
]
