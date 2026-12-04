# payments/views.py
import json
import requests
from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from .models import PaymentTransaction

@require_POST
def initiate_stk_push(request):
    data = json.loads(request.body)
    phone = data.get("phone_number")  # Accepts 07XXXXXXXX or 2547XXXXXXXX
    amount = int(round(float(data.get("amount", 0))))  # M-Pesa requires whole integers

    if not phone or amount < 1:
        return JsonResponse({"error": "Valid phone number and amount (KES >= 1) required."}, status=400)

    # 1. Create a pending transaction record
    tx = PaymentTransaction.objects.create(
        phone_number=phone,
        amount=amount,
    )

    # 2. Send STK Push request to PayHero
    url = "https://backend.payhero.co.ke/api/v2/payments"
    payload = {
        "amount": amount,
        "phone_number": phone,
        "channel_id": settings.PAYHERO_CHANNEL_ID,
        "provider": "m-pesa",
        "external_reference": str(tx.external_reference),
        "callback_url": settings.PAYHERO_CALLBACK_URL,
    }

    try:
        response = requests.post(
            url,
            json=payload,
            auth=(settings.PAYHERO_API_USERNAME, settings.PAYHERO_API_PASSWORD),
            timeout=15,
        )
        res_data = response.json()

        if response.status_code in (200, 201) and res_data.get("success"):
            tx.checkout_request_id = res_data.get("CheckoutRequestID")
            tx.save(update_fields=["checkout_request_id"])
            return JsonResponse({
                "message": "STK push sent. Check your phone to enter M-Pesa PIN.",
                "reference": str(tx.external_reference),
            })

        tx.status = "FAILED"
        tx.save(update_fields=["status"])
        return JsonResponse({"error": "Failed to initiate prompt", "details": res_data}, status=400)

    except requests.RequestException as e:
        return JsonResponse({"error": str(e)}, status=502)


@csrf_exempt
@require_POST
def payhero_callback(request):
    """
    Webhook endpoint called by PayHero once the user enters their PIN or cancels.
    Must be publicly accessible over HTTPS.
    """
    payload = json.loads(request.body)
    # PayHero wraps transaction details inside a 'response' object or top-level keys depending on event
    response_data = payload.get("response", payload)

    ext_ref = response_data.get("ExternalReference")
    result_code = response_data.get("ResultCode")
    receipt = response_data.get("MpesaReceiptNumber")

    if not ext_ref:
        return JsonResponse({"status": "ignored"}, status=400)

    try:
        tx = PaymentTransaction.objects.get(external_reference=ext_ref)
    except PaymentTransaction.DoesNotExist:
        return JsonResponse({"status": "not found"}, status=404)

    # Ensure idempotency: do not re-process an already completed payment
    if tx.status == "SUCCESS":
        return JsonResponse({"status": "already processed"})

    if result_code == 0 or response_data.get("Status") == "Success":
        tx.status = "SUCCESS"
        tx.mpesa_receipt = receipt
        tx.save(update_fields=["status", "mpesa_receipt"])
        # TODO: Fulfill the user's order / credit account here
    else:
        tx.status = "FAILED"
        tx.save(update_fields=["status"])

    return JsonResponse({"status": "received"})