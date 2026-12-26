from django.urls import path
from Admin import views

app_name = 'admin_portal'

urlpatterns = [
    path('', views.admin_login, name='login'),
    path('api/login/', views.api_endpoint, name='login_api'),
    path('logout/', views.admin_logout, name='logout'),
    path('overview/', views.overview, name='overview'),
    path('dashboard/', views.overview, name='dashboard'),
    path('reservations/', views.reservation_management, name='reservations'),
    path('rooms/', views.room_management, name='rooms'),
    path('staff/', views.team_management, name='staff'),
    path('revenue/', views.revenue_management, name='revenue'),
    path('contacts/', views.admin_contacts, name='contacts'),
    path('reservations/<int:guest_id>/<str:action/>', views.update_guest_status, name = "update_status_update")
]