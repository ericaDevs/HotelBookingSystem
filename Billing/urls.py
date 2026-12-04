from django.urls import path
from . import views

urlpatterns = [
    path("pay/", views.initiate_stk_push, name="initiate_stk_push"),
    path(
        "callback/<str:callback_token>/",
        views.payhero_callback,
        name="payhero_callback",
    ),
    path(
        "status/<uuid:external_reference>/",
        views.payment_status,
        name="payment_status",
    ),
]