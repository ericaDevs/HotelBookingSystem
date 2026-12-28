(function () {
  const form = document.getElementById("booking-form");
  if (!form) return;

  const feedback = document.getElementById("booking-feedback");
  const feedbackIcon = document.getElementById("booking-feedback-icon");
  const feedbackTitle = document.getElementById("booking-feedback-title");
  const feedbackMessage = document.getElementById("booking-feedback-message");
  const feedbackClose = document.getElementById("booking-feedback-close");
  const feedbackRetry = document.getElementById("booking-feedback-retry");
  const paymentMethod = document.getElementById("payment-method");
  const mpesaPanel = document.getElementById("panel-mpesa");
  const arrivalPanel = document.getElementById("panel-arrival");
  const mpesaTab = document.getElementById("tab-mpesa");
  const arrivalTab = document.getElementById("tab-arrival");
  const roomSelect = document.getElementById("selected-room");
  const summaryCard = document.getElementById("room-summary-card");
  const summaryEmpty = document.getElementById("room-summary-empty");
  const summaryCategory = document.getElementById("summary-room-category");
  const summaryRoomNumber = document.getElementById("summary-room-number");
  const summaryCapacity = document.getElementById("summary-room-capacity");
  const summaryNightlyRate = document.getElementById("summary-nightly-rate");
  const summaryNights = document.getElementById("summary-nights");
  const summaryTotalPrice = document.getElementById("summary-total-price");
  const guestPhone = form.elements.namedItem("phone_number");
  const mpesaPhone = document.getElementById("mpesa-phone");
  const checkInDate = form.elements.namedItem("check_in_date");
  const checkOutDate = form.elements.namedItem("check_out_date");
  let feedbackTimer;
  let previousFocus;
  let lastStatusUrl = null;
  let mpesaManuallyEdited = Boolean(mpesaPhone?.value);

  function calculateNights() {
    if (!checkInDate.value || !checkOutDate.value) return 0;
    const start = new Date(`${checkInDate.value}T00:00:00`);
    const end = new Date(`${checkOutDate.value}T00:00:00`);
    const diffDays = Math.round((end - start) / 86400000);
    return diffDays > 0 ? diffDays : 0;
  }

  function formatKes(value) {
    return `KES ${Number(value).toLocaleString("en-KE", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })}`;
  }

  function updateRoomSummary() {
    if (!roomSelect || !summaryCard) return;
    const selectedOption = roomSelect.options[roomSelect.selectedIndex];
    const hasRoom = Boolean(roomSelect.value && selectedOption && selectedOption.dataset.price);
    form.elements.namedItem("room").value = hasRoom ? roomSelect.value : "";
    summaryCard.classList.toggle("hidden", !hasRoom);
    if (summaryEmpty) summaryEmpty.classList.toggle("hidden", hasRoom);
    if (!hasRoom) return;

    const nightlyRate = Number(selectedOption.dataset.price || 0);
    const nights = calculateNights();
    if (summaryCategory) summaryCategory.textContent = selectedOption.dataset.category || "";
    if (summaryRoomNumber) {
      summaryRoomNumber.textContent = `Room ${selectedOption.dataset.roomNumber || ""}`;
    }
    if (summaryCapacity) {
      const beds = selectedOption.dataset.beds || "1";
      const adults = selectedOption.dataset.adults || "1";
      summaryCapacity.textContent = `${beds} bed · ${adults} adults`;
    }
    if (summaryNightlyRate) summaryNightlyRate.textContent = formatKes(nightlyRate);
    if (summaryNights) {
      summaryNights.textContent = nights > 0 ? `${nights} night${nights === 1 ? "" : "s"}` : "Select valid dates";
    }
    if (summaryTotalPrice) {
      summaryTotalPrice.textContent = nights > 0 ? formatKes(nightlyRate * nights) : "—";
    }
  }

  checkInDate.addEventListener("change", () => {
    if (checkInDate.value) {
      const nextDay = new Date(`${checkInDate.value}T00:00:00`);
      nextDay.setDate(nextDay.getDate() + 1);
      const minOut = nextDay.toISOString().split("T")[0];
      checkOutDate.min = minOut;
      if (!checkOutDate.value || checkOutDate.value <= checkInDate.value) {
        checkOutDate.value = minOut;
      }
    } else {
      checkOutDate.min = checkInDate.min;
    }
    updateRoomSummary();
  });

  checkOutDate.addEventListener("change", updateRoomSummary);

  function createFeedbackIcon(status) {
    const namespace = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(namespace, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "2");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    svg.classList.add("booking-feedback-symbol");

    const shape = document.createElementNS(namespace, status === "loading" ? "circle" : "path");
    if (status === "loading") {
      shape.setAttribute("cx", "12");
      shape.setAttribute("cy", "12");
      shape.setAttribute("r", "9");
      shape.setAttribute("stroke-dasharray", "38 18");
    } else {
      shape.setAttribute(
        "d",
        status === "success" ? "m5 12 4 4L19 6" : "m18 6-12 12M6 6l12 12",
      );
    }
    svg.appendChild(shape);
    return svg;
  }

  function showFeedback(message, status, persistent = false, showRetry = false) {
    window.clearTimeout(feedbackTimer);
    const titleNames = {
      loading: "Processing",
      success: "Success",
      error: "Unable to complete",
    };
    feedback.dataset.status = status;
    feedbackIcon.className = `booking-feedback-icon booking-feedback-icon--${status}`;
    feedbackIcon.replaceChildren(createFeedbackIcon(status));
    feedbackTitle.textContent = titleNames[status];
    feedbackMessage.textContent = message;
    feedbackMessage.setAttribute("role", status === "error" ? "alert" : "status");
    feedbackMessage.setAttribute("aria-live", status === "error" ? "assertive" : "polite");
    if (feedbackRetry) feedbackRetry.classList.toggle("hidden", !showRetry);
    if (!feedback.classList.contains("is-open")) {
      previousFocus = document.activeElement;
      feedback.classList.add("is-open");
      feedback.setAttribute("aria-hidden", "false");
      feedbackClose.focus();
    }
    if (!persistent) {
      feedbackTimer = window.setTimeout(hideFeedback, 6000);
    }
  }

  function hideFeedback() {
    window.clearTimeout(feedbackTimer);
    feedback.classList.remove("is-open");
    feedback.setAttribute("aria-hidden", "true");
    if (previousFocus && previousFocus.isConnected) previousFocus.focus();
    previousFocus = null;
  }

  function clearFeedback() {
    hideFeedback();
    feedbackMessage.textContent = "";
    form.querySelectorAll("[data-validation-error]").forEach((input) => {
      input.setCustomValidity("");
      input.removeAttribute("aria-invalid");
      delete input.dataset.validationError;
    });
  }

  feedbackClose.addEventListener("click", () => {
    hideFeedback();
  });

  feedback.addEventListener("click", (event) => {
    if (event.target === feedback) hideFeedback();
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && feedback.classList.contains("is-open")) {
      hideFeedback();
    }
  });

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

  function clearBookingFields() {
    form.querySelectorAll('input:not([type="hidden"]), textarea').forEach((field) => {
      if (field.name !== "check_in_date" && field.name !== "check_out_date") {
        field.value = "";
      }
    });
    form.querySelectorAll("[data-validation-error]").forEach((field) => {
      field.setCustomValidity("");
      field.removeAttribute("aria-invalid");
      delete field.dataset.validationError;
    });
    form.elements.namedItem("room").value = "";
    if (roomSelect) roomSelect.value = "";
    mpesaManuallyEdited = false;
    checkOutDate.min = checkInDate.min;
    setPaymentMethod("M-Pesa");
    updateRoomSummary();
  }

  mpesaTab.addEventListener("click", () => setPaymentMethod("M-Pesa"));
  arrivalTab.addEventListener("click", () => setPaymentMethod("Pay on Arrival"));

  if (mpesaPhone && guestPhone) {
    mpesaPhone.addEventListener("input", () => {
      mpesaManuallyEdited = Boolean(mpesaPhone.value.trim());
    });
    guestPhone.addEventListener("input", () => {
      if (!mpesaManuallyEdited) mpesaPhone.value = guestPhone.value;
    });
  }

  if (roomSelect) {
    roomSelect.addEventListener("change", updateRoomSummary);
    updateRoomSummary();
  }

  if (feedbackRetry) {
    feedbackRetry.addEventListener("click", () => {
      if (!lastStatusUrl) return;
      showFeedback("Checking payment status...", "loading", true, false);
      pollPaymentStatus(lastStatusUrl);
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
    lastStatusUrl = statusUrl;
    const attempts = 12; // 12 attempts x 5s = 60s timeout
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
          lastStatusUrl = null;
          showFeedback(
            "Payment successful! Your booking is confirmed. A confirmation email will be sent to your inbox.",
            "success",
          );
          clearBookingFields();
          return;
        }
        if (result.status === "FAILED") {
          lastStatusUrl = null;
          showFeedback(
            "Payment wasn't completed, so your booking wasn't confirmed. Please try again.",
            "error",
            true,
          );
          return;
        }
        statusUnavailable = false;
        showFeedback("Payment is processing. Please wait for M-Pesa confirmation.", "loading", true);
      } catch (error) {
        statusUnavailable = true;
      }
    }

    showFeedback(
      statusUnavailable
        ? "Payment is still processing, but we couldn't check its status. Use 'Check status again' below."
        : "Payment is still waiting for confirmation. Enter your M-Pesa PIN if prompted, then click 'Check status again'.",
      statusUnavailable ? "error" : "loading",
      true,
      true,
    );
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearFeedback();

    if (!form.checkValidity()) {
      const invalidField = form.querySelector(":invalid");
      showFeedback(
        invalidField?.validationMessage || "Please check the required booking details and try again.",
        "error",
      );
      return;
    }

    const validation = collectAndValidate();
    if (validation.message) {
      const field = form.elements.namedItem(validation.field);
      if (field && field.setCustomValidity) {
        field.dataset.validationError = "true";
        field.setAttribute("aria-invalid", "true");
        field.setCustomValidity(validation.message);
      }
      showFeedback(validation.message, "error");
      return;
    }

    const submitButton = event.submitter;
    if (submitButton) submitButton.disabled = true;
    showFeedback(
      paymentMethod.value === "M-Pesa" ? "Payment processing..." : "Processing your booking...",
      "loading",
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
        showFeedback(message, "error");
        return;
      }

      if (result.payment_status && result.status_url) {
        if (result.payment_status === "FAILED") {
          showFeedback("We couldn't start the payment. Please try again or choose Pay on Arrival.", "error");
        } else {
          showFeedback(
            result.payment_status === "QUEUED"
              ? "M-Pesa prompt sent. Enter your PIN to complete payment."
              : "Payment is processing. Please wait for confirmation and do not submit again.",
            "loading",
            true,
          );
          pollPaymentStatus(result.status_url);
        }
      } else {
        showFeedback("Booking confirmed. Payment is due on arrival. A confirmation email will be sent shortly.", "success");
        clearBookingFields();
      }
    } catch (error) {
      showFeedback("We couldn't reach the booking service. Check your connection and try again.", "error");
    } finally {
      if (submitButton) submitButton.disabled = false;
    }
  });
})();