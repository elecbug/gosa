import { api, sessionChanges } from "./api.js";
import { setLanguage, t } from "./i18n.js";

const form = document.querySelector("form");
const errorBox = document.getElementById("auth-error");
const language = document.getElementById("ui-language");
const switchMode = document.getElementById("auth-switch");
switchMode.hash = location.hash;
const submit = form.querySelector("button");
let unlockAt = 0;

function showRegistrationWait() {
  const seconds = Math.ceil((unlockAt - Date.now()) / 1000);
  if (seconds > 0) {
    errorBox.textContent = t("Too many incorrect invitation codes. Try registering again in {seconds} seconds.", { seconds });
    errorBox.hidden = false;
  } else {
    errorBox.hidden = true;
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (submit.disabled) return;
  submit.disabled = true;
  errorBox.hidden = true;
  try {
    const path = form.getAttribute("action").slice("/api/".length);
    await api(path, "POST", Object.fromEntries(new FormData(form)));
    sessionChanges?.postMessage("changed");
    history.replaceState(null, "", location.pathname + location.hash);
    location.reload();
  } catch (error) {
    errorBox.textContent = error.message;
    errorBox.hidden = false;
    if (error.status === 429 && error.retryAfter > 0) {
      unlockAt = Date.now() + error.retryAfter * 1000;
      setTimeout(() => {
        unlockAt = 0;
        submit.disabled = false;
        errorBox.hidden = true;
      }, error.retryAfter * 1000);
    } else {
      submit.disabled = false;
    }
  }
});

let preference = language.value;
language.disabled = false;
language.addEventListener("change", async () => {
  language.disabled = true;
  try {
    const response = await api("preferences/language", "PUT", {
      language: language.value === "auto" ? null : language.value,
    });
    setLanguage((await response.json()).language);
    preference = language.value;
    showRegistrationWait();
  } catch (error) {
    language.value = preference;
    errorBox.textContent = error.message;
    errorBox.hidden = false;
  } finally {
    language.disabled = false;
  }
});
