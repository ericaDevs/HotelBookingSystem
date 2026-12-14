(function () {
  const form = document.getElementById("booking-form");
  if (!form) return;

  const feedback = document.getElementById("booking-feedback");
  const paymentMethod = document.getElementById("payment-method");
  const mpesaPanel = document.getElementById("panel-mpesa");
  const arrivalPanel = document.getElementById("panel-arrival");
  const mpesaTab = document.getElementById("tab-mpesa");
  const arrivalTab = document.getElementById("tab-arrival");
  const roomSelect = document.getElementById("selected-room");
  const guestPhone = form.elements.namedItem("phone_number");
  const mpesaPhone = document.getElementById("mpesa-phone");
  const checkInDate = form.elements.namedItem("check_in_date");
  const checkOutDate = form.elements.namedItem("check_out_date");
  let feedbackTimer;

  checkInDate.addEventListener("change", () => {
    checkOutDate.min = checkInDate.value || checkInDate.min;
  });

  function showFeedback(message, isError, persistent) {
    window.clearTimeout(feedbackTimer);
    feedback.textContent = message;
    feedback.classList.remove(
      "hidden",
      "bg-secondary-fixed",
      "text-on-secondary-fixed",
      "bg-tertiary-fixed",
      "text-on-tertiary-fixed",
    );
    feedback.classList.add(isError ? "bg-secondary-fixed" : "bg-tertiary-fixed");
    feedback.classList.add(isError ? "text-on-secondary-fixed" : "text-on-tertiary-fixed");
    feedback.setAttribute("role", isError ? "alert" : "status");
    if (!persistent) {
      feedbackTimer = window.setTimeout(() => feedback.classList.add("hidden"), 6000);
    }
  }

  function clearFeedback() {
    window.clearTimeout(feedbackTimer);
    feedback.textContent = "";
    feedback.classList.add("hidden");
    feedback.classList.remove(
      "bg-secondary-fixed",
      "text-on-secondary-fixed",
      "bg-tertiary-fixed",
      "text-on-tertiary-fixed",
    );
    form.querySelectorAll("[data-validation-error]").forEach((input) => {
      input.setCustomValidity("");
      input.removeAttribute("aria-invalid");
      delete input.dataset.validationError;
    });
  }

  function setPaymentMethod(method) {
    const isMpesa = method === "M-Pesa";
    paymentMethod.value = method;
    mpesaPanel.classList.toggle("hidden", !isMpesa);
    mpesaPanel.classList.toggle("flex", isMpesa);
    arrivalPanel.classList.toggle("hidden", isMpesa);
    arrivalPanel.classList.toggle("flex", !isMpesa);
    mpesaTab.setAttribute("aria-pressed", String(isMpesa));
    arrivalTab.setAttribute("aria-pressed", String(!isMpesa));

    const activeTab = isMpesa ? mpesaTab : arrivalTab;
    const activeColor = isMpesa ? "text-tertiary" : "text-secondary";
    const activeStyle = isMpesa
      ? "p-space-md rounded-xl text-left transition-all flex flex-col justify-between gap-space-sm bg-tertiary-fixed/30 text-on-tertiary-fixed shadow-sm"
      : "p-space-md rounded-xl text-left transition-all flex flex-col justify-between gap-space-sm bg-secondary/10 text-secondary shadow-sm";
    const inactiveStyle =
      "p-space-md rounded-xl text-left transition-all flex flex-col justify-between gap-space-sm bg-surface-container-low text-on-surface hover:bg-surface-container shadow-sm";

    [mpesaTab, arrivalTab].forEach((tab) => {
      tab.className = tab === activeTab ? activeStyle : inactiveStyle;
      const radio = tab.firstElementChild?.lastElementChild;
      if (radio) {
        const icon = document.createElement("i");
        icon.dataset.lucide = tab === activeTab ? "disc" : "circle";
        icon.className = tab === activeTab ? `${activeColor} text-xl` : "text-outline text-xl";
        radio.replaceWith(icon);
      }
    });
    if (window.lucide) window.lucide.createIcons();
  }

  mpesaTab.addEventListener("click", () => setPaymentMethod("M-Pesa"));
  arrivalTab.addEventListener("click", () => setPaymentMethod("Pay on Arrival"));

  if (mpesaPhone && guestPhone) {
    guestPhone.addEventListener("input", () => {
      if (!mpesaPhone.value) mpesaPhone.value = guestPhone.value;
    });
  }

  if (roomSelect) {
    roomSelect.addEventListener("change", () => {
      form.elements.namedItem("room").value = roomSelect.value;
    });
  }

  function collectAndValidate() {
    const data = {
      full_name: form.elements.namedItem("full_name").value.trim().replace(/\s+/g, " "),
      Id_no: form.elements.namedItem("Id_no").value.trim(),
      email: form.elements.namedItem("email").value.trim().toLowerCase(),
      phone_number: form.elements.namedItem("phone_number").value.replace(/[\s()-]/g, ""),
      mpesa_phone_number: mpesaPhone?.value.trim() || form.elements.namedItem("phone_number").value.replace(/[\s()-]/g, ""),
      county_of_origin: form.elements.namedItem("county_of_origin").value.trim().replace(/\s+/g, " "),
      country: form.elements.namedItem("country").value.trim().replace(/\s+/g, " "),
      check_in_date: form.elements.namedItem("check_in_date").value,
      check_out_date: form.elements.namedItem("check_out_date").value,
      room: form.elements.namedItem("room").value,
      payment_method: paymentMethod.value,
    };

    Object.keys(data).forEach((key) => {
      const input = form.elements.namedItem(key);
      if (input) input.value = data[key];
    });

    if (!data.full_name || data.full_name.length > 50) {
      return { field: "full_name", message: "Enter a name of 1 to 50 characters." };
    }
    if (!data.email || !form.elements.namedItem("email").validity.valid) {
      return { field: "email", message: "Enter a valid email address." };
    }
    if (!/^\+?\d{7,15}$/.test(data.phone_number)) {
      return { field: "phone_number", message: "Enter a valid phone number using 7 to 15 digits." };
    }
    if (
      data.payment_method === "M-Pesa" &&
      !/^(?:\+?254[17]\d{8}|0[17]\d{8}|[17]\d{8})$/.test(
        data.mpesa_phone_number.replace(/[\s()-]/g, ""),
      )
    ) {
      return { field: "mpesa_phone_number", message: "Enter a valid Kenyan M-Pesa number." };
    }
    if (!data.Id_no || data.Id_no.length > 12) {
      return { field: "Id_no", message: "Enter an ID or passport number of up to 12 characters." };
    }
    if (!data.county_of_origin || data.county_of_origin.length > 50) {
      return { field: "county_of_origin", message: "Enter a county of up to 50 characters." };
    }
    if (!data.country || data.country.length > 50) {
      return { field: "country", message: "Enter a country of up to 50 characters." };
    }
    if (!data.check_in_date || !data.check_out_date) {
      return { field: !data.check_in_date ? "check_in_date" : "check_out_date", message: "Enter both stay dates." };
    }
    if (data.check_in_date < form.elements.namedItem("check_in_date").min) {
      return { field: "check_in_date", message: "Check-in cannot be in the past." };
    }
    if (data.check_out_date <= data.check_in_date) {
      return { field: "check_out_date", message: "Check-out must be after check-in." };
    }
    if (!data.room) {
      return { field: "room", message: "Select an available room." };
    }
    if (!["M-Pesa", "Pay on Arrival"].includes(data.payment_method)) {
      return { field: "payment_method", message: "Select a payment method." };
    }
    return { data };
  }

  async function pollPaymentStatus(statusUrl) {
    const attempts = 5;
    let statusUnavailable = false;

    for (let attempt = 0; attempt < attempts; attempt += 1) {
      await new Promise((resolve) => window.setTimeout(resolve, 5000));
      try {
        const response = await fetch(statusUrl, {
          credentials: "same-origin",
          headers: { "Accept": "application/json" },
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || "Could not check payment status.");

        if (result.status === "SUCCESS" && result.booking_status === "CONFIRMED") {
          showFeedback("Payment processed successfully. Your booking is confirmed.", false);
          return;
        }
        if (result.status === "FAILED") {
          showFeedback(
            "Payment was not completed, so your booking was not confirmed. Please start a new booking or contact the hotel.",
            true,
            true,
          );
          return;
        }
        statusUnavailable = false;
        showFeedback("Payment is processing. Please wait for M-Pesa confirmation.", false, true);
      } catch (error) {
        statusUnavailable = true;
      }
    }

    showFeedback(
      statusUnavailable
        ? "Payment is still processing, but we couldn't check its status. Please wait before trying again."
        : "Payment is still processing. Please wait for confirmation before submitting again.",
      statusUnavailable,
      true,
    );
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearFeedback();

    if (!form.reportValidity()) return;

    const validation = collectAndValidate();
    if (validation.message) {
      const field = form.elements.namedItem(validation.field);
      if (field && field.setCustomValidity) {
        field.dataset.validationError = "true";
        field.setAttribute("aria-invalid", "true");
        field.setCustomValidity(validation.message);
        field.reportValidity();
      }
      showFeedback(validation.message, true);
      return;
    }

    const submitButton = event.submitter;
    if (submitButton) submitButton.disabled = true;
    showFeedback(
      paymentMethod.value === "M-Pesa" ? "Payment processing..." : "Processing your booking...",
      false,
      true,
    );

    try {
      const response = await fetch(form.action, {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Accept": "application/json",
          "Content-Type": "application/json",
          "X-CSRFToken": form.elements.namedItem("csrfmiddlewaretoken").value,
        },
        body: JSON.stringify(validation.data),
      });
      const result = await response.json();

      if (!response.ok) {
        const fieldErrors = result.errors || {};
        const firstError = Object.entries(fieldErrors)[0];
        const message = firstError
          ? `${firstError[1].join(" ")}`
          : result.payment_status === "FAILED"
            ? "We couldn't start the payment. Please try again or choose Pay on Arrival."
            : response.status === 503
              ? "Online payment is temporarily unavailable. Please choose Pay on Arrival or try again later."
              : "We couldn't process your booking. Please check your details and try again.";
        const field = firstError && form.elements.namedItem(firstError[0]);
        if (field && field.focus) field.focus();
        showFeedback(message, true);
        return;
      }

      if (result.payment_status && result.status_url) {
        if (result.payment_status === "FAILED") {
          showFeedback("We couldn't start the payment. Please try again or choose Pay on Arrival.", true);
        } else {
          showFeedback(
            result.payment_status === "QUEUED"
              ? "M-Pesa prompt sent. Enter your PIN to complete payment."
              : "Payment is processing. Please wait for confirmation and do not submit again.",
            false,
            true,
          );
          pollPaymentStatus(result.status_url);
        }
      } else {
        showFeedback("Booking confirmed. Payment is due on arrival.", false);
      }
    } catch (error) {
      showFeedback("We couldn't reach the booking service. Check your connection and try again.", true);
    } finally {
      if (submitButton) submitButton.disabled = false;
    }
  });
})();