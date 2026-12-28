from django.urls import path
from . import views

app_name = 'staff'

urlpatterns = [
    path('login/', views.staff_login, name='login'),
    path('logout/', views.staff_logout, name='logout'),
    path('overview/', views.staff_dashboard, name='dashboard'),
    path('reservations/', views.staff_reservations, name='reservations'),
    path('reservations/<int:guest_id>/<str:action>/', views.staff_update_guest_status, name='update_guest_status'),
    path('rooms/', views.staff_rooms, name='rooms'),
    path('contacts/', views.staff_contacts, name='contacts'),
]
