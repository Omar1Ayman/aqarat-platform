from django.urls import path

from . import views

app_name = "properties"

urlpatterns = [
    path("", views.project_list, name="list"),
    path("map/", views.projects_map, name="map"),
    path("<slug:slug>/brochure.pdf", views.project_brochure, name="brochure"),
    path("<slug:slug>/", views.project_detail, name="detail"),
]
