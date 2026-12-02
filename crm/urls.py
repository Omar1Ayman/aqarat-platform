from django.urls import path

from . import views

app_name = "crm"

urlpatterns = [
    path("book/<slug:slug>/", views.book_viewing, name="book"),
    path("wa/<slug:slug>/", views.wa_capture, name="wa_capture"),
    path("wa/<slug:slug>/skip/", views.wa_skip, name="wa_skip"),
    path("api/slots/", views.slots_api, name="slots_api"),
]
