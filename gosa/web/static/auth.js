import { api, sessionChanges } from "./api.js";
import { setLanguage } from "./i18n.js";

const form = document.querySelector("form");
const errorBox = document.getElementById("auth-error");
const language = document.getElementById("ui-language");
const switchMode = document.getElementById("auth-switch");
switchMode.hash = location.hash;

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const submit = form.querySelector("button");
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
    submit.disabled = false;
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
    errorBox.hidden = true;
  } catch (error) {
    language.value = preference;
    errorBox.textContent = error.message;
    errorBox.hidden = false;
  } finally {
    language.disabled = false;
  }
});
