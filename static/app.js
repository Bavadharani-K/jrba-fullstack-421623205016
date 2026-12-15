
const $ = (id) => document.getElementById(id);

let currentUser = null;
let selectedHour = null;

async function api(url, options = {}) {
    let response;
    try {
        response = await fetch(url, {
            ...options,
            headers: {
                ...(options.body ? { "Content-Type": "application/json" } : {}),
                ...(options.headers || {})
            }
        });
    } catch {
        throw new Error("Cannot reach server. Please try again.");
    }

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
        const details = data.details
            ? " " + Object.values(data.details).join(", ")
            : "";
        throw new Error((data.error || "Request failed") + details);
    }
    return data;
}

function showMessage(message) {
    $("message").textContent = message;
}

function getList(data, key) {
    return Array.isArray(data) ? data : (data[key] || []);
}

function slotText(hour) {
    return typeof slotLabel === "function"
        ? slotLabel(hour)
        : `${hour % 12 || 12} ${hour < 12 ? "AM" : "PM"}`;
}

function money(amount) {
    return typeof formatRupees === "function"
        ? formatRupees(amount)
        : "₹" + Number(amount || 0).toLocaleString("en-IN");
}

function today() {
    if (typeof todayISO === "function") return todayISO();
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

async function loadCourts() {
    const data = await api("/api/courts");
    const courts = getList(data, "courts");
    $("court-select").replaceChildren();

    courts.forEach(court => {
        const option = document.createElement("option");
        option.value = court.id;
        option.textContent = `${court.name} - ${court.sport}`;
        $("court-select").appendChild(option);
    });
}

async function loadSlots() {
    const courtId = $("court-select").value;
    const date = $("date-input").value;
    const container = $("slots");

    container.textContent = "Loading…";
    selectedHour = null;
    $("book-btn").disabled = true;

    if (!courtId || !date) {
        container.textContent = "Select a court and date.";
        return;
    }

    try {
        const data = await api(
            `/api/courts/${courtId}/slots?date=${encodeURIComponent(date)}`
        );
        const slots = getList(data, "slots");
        container.replaceChildren();

        for (let hour = 6; hour <= 21; hour++) {
            const slot = slots.find(s =>
                Number(s.hour ?? s.start_hour) === hour
            );
            const available = slot
                ? (slot.available === true || slot.status === "available")
                : false;

            const button = document.createElement("button");
            button.type = "button";
            button.dataset.hour = hour;
            button.textContent = slotText(hour);

            if (available) {
                button.className = "available";
                button.addEventListener("click", () => {
                    container.querySelectorAll("button").forEach(b =>
                        b.classList.remove("selected")
                    );
                    button.classList.add("selected");
                    selectedHour = hour;
                    $("book-btn").disabled = !currentUser;
                });
            } else {
                button.className = "booked";
                button.disabled = true;
            }
            container.appendChild(button);
        }
    } catch (error) {
        container.textContent = error.message;
    }
}

function setLoggedIn(user) {
    currentUser = user;
    $("user-info").textContent = `Logged in as ${user.name}`;
    $("logout-btn").hidden = false;
    $("login-form").hidden = true;
    $("register-form").hidden = true;
    $("book-btn").disabled = selectedHour === null;
    loadBookings();
}

function setLoggedOut() {
    currentUser = null;
    $("user-info").textContent = "Please login to book a court.";
    $("logout-btn").hidden = true;
    $("login-form").hidden = false;
    $("register-form").hidden = false;
    $("book-btn").disabled = true;
    $("my-bookings").replaceChildren();
}

$("login-form").addEventListener("submit", async event => {
    event.preventDefault();
    try {
        const data = await api("/api/auth/login", {
            method: "POST",
            body: JSON.stringify({
                email: $("login-email").value,
                password: $("login-password").value
            })
        });
        setLoggedIn(data.user || data);
        showMessage("Login successful");
    } catch (error) {
        showMessage(error.message);
    }
});

$("register-form").addEventListener("submit", async event => {
    event.preventDefault();
    try {
        const data = await api("/api/auth/register", {
            method: "POST",
            body: JSON.stringify({
                name: $("reg-name").value,
                email: $("reg-email").value,
                password: $("reg-password").value
            })
        });
        setLoggedIn(data.user || data);
        showMessage("Registration successful");
    } catch (error) {
        showMessage(error.message);
    }
});

$("logout-btn").addEventListener("click", async () => {
    try {
        await api("/api/auth/logout", { method: "POST" });
        setLoggedOut();
        showMessage("Logged out");
        await loadSlots();
    } catch (error) {
        showMessage(error.message);
    }
});

async function loadBookings() {
    if (!currentUser) return;

    try {
        const data = await api("/api/bookings/mine");
        const bookings = getList(data, "bookings");
        const list = $("my-bookings");
        list.replaceChildren();

        bookings.forEach(booking => {
            const li = document.createElement("li");
            li.dataset.id = booking.id;

            const courtName = booking.court_name || booking.court || `Court ${booking.court_id}`;
            const time = slotText(Number(booking.start_hour));
            li.appendChild(document.createTextNode(
                `#${booking.id} | ${courtName} | ${booking.date || booking.play_date} | ${time} | ${money(booking.amount)} | ${booking.status} `
            ));

            if (booking.status === "booked") {
                const cancel = document.createElement("button");
                cancel.type = "button";
                cancel.className = "cancel-btn";
                cancel.textContent = "Cancel";
                cancel.addEventListener("click", async () => {
                    try {
                        await api(`/api/bookings/${booking.id}/cancel`, {
                            method: "POST"
                        });
                        showMessage("Booking cancelled");
                        await loadBookings();
                        await loadSlots();
                    } catch (error) {
                        showMessage(error.message);
                    }
                });
                li.appendChild(cancel);
            }
            list.appendChild(li);
        });
    } catch (error) {
        showMessage(error.message);
    }
}

$("book-btn").addEventListener("click", async () => {
    if (!currentUser || selectedHour === null) {
        showMessage("Please login and select a time slot.");
        return;
    }

    try {
        const data = await api("/api/bookings", {
            method: "POST",
            body: JSON.stringify({
                court_id: Number($("court-select").value),
                date: $("date-input").value,
                start_hour: selectedHour,
                hours: Number($("hours-select").value)
            })
        });

        showMessage(`Booked! Booking #${data.id} – ${money(data.amount)}`);
        await loadSlots();
        await loadBookings();
    } catch (error) {
        showMessage(error.message);
    }
});

$("court-select").addEventListener("change", loadSlots);
$("date-input").addEventListener("change", loadSlots);

async function init() {
    $("date-input").value = today();

    try {
        await loadCourts();
        await loadSlots();

        try {
            const data = await api("/api/auth/me");
            setLoggedIn(data.user || data);
        } catch {
            setLoggedOut();
        }
    } catch (error) {
        showMessage(error.message);
    }
}

init();
