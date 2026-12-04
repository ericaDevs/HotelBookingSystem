from django.urls import path
from . import views

urlpatterns = [
    path("pay/", views.initiate_stk_push, name="initiate_stk_push"),
    path("callback/", views.payhero_callback, name="payhero_callback"),
]