from django.urls import path

from . import views, views_admin

app_name = "dashboard"

urlpatterns = [
    path("", views.index, name="index"),
    path("reports/", views.reports, name="reports"),
    path("leads/", views.leads_list, name="leads"),
    path("control/", views_admin.control_center, name="control"),
    path("appearance/", views_admin.site_appearance, name="appearance"),
    path("executive/", views_admin.executive_summary, name="executive"),
    path("team/", views_admin.team, name="team"),
    path("roles/", views_admin.roles_guide, name="roles"),
    path("leads/export/", views_admin.leads_export, name="leads_export"),
    path("leads/import/", views_admin.leads_import, name="leads_import"),
    path("leads/bulk/", views_admin.leads_bulk, name="leads_bulk"),
    path("leads/new/", views.lead_create, name="lead_create"),
    path("leads/<int:pk>/", views.lead_detail, name="lead_detail"),
    path("leads/<int:pk>/status/", views.lead_status, name="lead_status"),
    path("leads/<int:pk>/template-used/", views.lead_template_used, name="lead_template_used"),
    path("leads/<int:pk>/unit-sent/", views.lead_unit_sent, name="lead_unit_sent"),
    path("followups/", views.followups, name="followups"),
    path("followups/<int:pk>/done/", views.followup_done, name="followup_done"),
    path("appointments/", views.appointments, name="appointments"),
    path("appointments/<int:pk>/status/", views.appointment_status, name="appointment_status"),
]
