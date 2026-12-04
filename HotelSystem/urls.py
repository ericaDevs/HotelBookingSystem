"""
URL configuration for HotelSystem project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.contrib.staticfiles.urls import staticfiles_urlpatterns
from django.urls import path, include
from django.conf import settings
from . import views
from Properties import views as properties_views
from Admin.views import contacts as contacts_view

app_name = 'public'

urlpatterns = [
    path(settings.LOGIN_URL, include('Admin.urls'), name = 'admin'),
    path('staff/', include('Staff.urls'), name='staff'),
    path('', views.home, name='home'),
    path('about/', views.about, name='about'),
    path('contact/', contacts_view, name='contact'),
    path('rooms/', properties_views.rooms, name='rooms'),
    path('rooms/<int:id>/', properties_views.room_details, name='per_room'),
    path('gallery/', properties_views.gallery, name='gallery'),
    path('gallery/rooms/', properties_views.rooms, name='legacy_rooms'),
    path('bookings/', include('Reservations.urls')),
    path('payments/', include('Billing.urls')),
] 

urlpatterns += staticfiles_urlpatterns()
if settings.DEBUG:
    from django.conf.urls.static import static

    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
