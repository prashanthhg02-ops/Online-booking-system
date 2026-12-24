const form = document.querySelector("#booking-form");
const serviceSelect = document.querySelector("#service");
const dateInput = document.querySelector("#date");
const slotsContainer = document.querySelector("#slots");
const submitButton = document.querySelector("#submit-button");
const formMessage = document.querySelector("#form-message");
const confirmation = document.querySelector("#confirmation");
const confirmationDetails = document.querySelector("#confirmation-details");
const bookAnotherButton = document.querySelector("#book-another");

let selectedTime = "";
let loadingSlots = false;

function localDateString(date) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function updateSubmitState() {
  submitButton.disabled = !(
    serviceSelect.value &&
    dateInput.value &&
    selectedTime &&
    form.checkValidity() &&
    !loadingSlots
  );
}

function showSlotMessage(message) {
  slotsContainer.replaceChildren();
  const text = document.createElement("p");
  text.className = "slot-message";
  text.textContent = message;
  slotsContainer.append(text);
}

function formatTime(value) {
  return new Intl.DateTimeFormat(undefined, {
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date(`2000-01-01T${value}:00`));
}

async function loadServices() {
  serviceSelect.disabled = true;
  try {
    const response = await fetch("/api/services");
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Couldn't load services.");

    serviceSelect.replaceChildren(new Option("Select a service", ""));
    result.services.forEach((service) => {
      serviceSelect.add(new Option(service.name, service.id));
    });
    serviceSelect.disabled = false;
    updateSubmitState();
  } catch (error) {
    serviceSelect.replaceChildren(new Option("Services unavailable", ""));
    formMessage.textContent = error.message;
  }
}

async function loadAvailability() {
  selectedTime = "";
  updateSubmitState();
  if (!dateInput.value) {
    showSlotMessage("Choose a date to see available times.");
    return;
  }

  loadingSlots = true;
  updateSubmitState();
  showSlotMessage("Checking available times…");
  try {
    const response = await fetch(`/api/availability?date=${encodeURIComponent(dateInput.value)}`);
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Couldn't load available times.");
    slotsContainer.replaceChildren();
    if (result.slots.length === 0) {
      showSlotMessage("No times left on this date. Please try another day.");
      return;
    }

    result.slots.forEach((time) => {
      const button = document.createElement("button");
      button.className = "slot-button";
      button.type = "button";
      button.textContent = formatTime(time);
      button.setAttribute("aria-pressed", "false");
      button.addEventListener("click", () => {
        selectedTime = time;
        slotsContainer.querySelectorAll(".slot-button").forEach((slot) => {
          slot.setAttribute("aria-pressed", String(slot === button));
        });
        formMessage.textContent = "";
        updateSubmitState();
      });
      slotsContainer.append(button);
    });
  } catch (error) {
    showSlotMessage(error.message);
  } finally {
    loadingSlots = false;
    updateSubmitState();
  }
}

function formatDate(value) {
  return new Intl.DateTimeFormat(undefined, {
    weekday: "long",
    month: "long",
    day: "numeric",
    year: "numeric",
  }).format(new Date(`${value}T12:00:00`));
}

serviceSelect.addEventListener("change", updateSubmitState);
dateInput.addEventListener("change", () => {
  formMessage.textContent = "";
  loadAvailability();
});
form.addEventListener("input", updateSubmitState);

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  formMessage.textContent = "";
  updateSubmitState();
  if (submitButton.disabled) return;

  submitButton.disabled = true;
  submitButton.querySelector("span").textContent = "Confirming…";
  const data = new FormData(form);
  const booking = {
    service_id: data.get("service_id"),
    date: data.get("date"),
    time: selectedTime,
    name: data.get("name"),
    email: data.get("email"),
    phone: data.get("phone"),
    notes: data.get("notes"),
  };

  try {
    const response = await fetch("/api/bookings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(booking),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Booking could not be completed.");

    const serviceName = serviceSelect.selectedOptions[0].textContent;
    confirmationDetails.textContent =
      `${serviceName} · ${formatDate(booking.date)} at ${formatTime(booking.time)}`;
    form.hidden = true;
    confirmation.hidden = false;
  } catch (error) {
    formMessage.textContent = error.message;
    if (error.message.includes("just booked")) loadAvailability();
    updateSubmitState();
  } finally {
    submitButton.querySelector("span").textContent = "Confirm appointment";
  }
});

bookAnotherButton.addEventListener("click", () => {
  form.reset();
  form.hidden = false;
  confirmation.hidden = true;
  selectedTime = "";
  formMessage.textContent = "";
  showSlotMessage("Choose a date to see available times.");
  updateSubmitState();
});

const today = new Date();
dateInput.min = localDateString(today);
const lastDate = new Date(today);
lastDate.setDate(lastDate.getDate() + 90);
dateInput.max = localDateString(lastDate);
loadServices();
