import { api as request, sessionChanges } from "./api.js";
import { t, setLanguage } from "./i18n.js";
import { el, btn, field, fields, heading, panel, icons, icon, saveFile } from "./ui.js";
import { tabs, drawForm, outputFields, docNames, hasAllMatchesQuota } from "./forms.js";

const $ = (id) => document.getElementById(id);
let project,
  defaults,
  fonts,
  sample,
  maxImagesPerProject,
  maxQuestionsPerProject,
  tab = "metadata",
  raw = false,
  rawChanged = false,
  index = 0;
const account = $("account").textContent.trim();
let languagePreference = null,
  projectId = null,
  revision = null,
  dirty = false,
  editVersion = 0,
  workspaceVersion = 0,
  pendingSave = null;
let pages = [],
  page = 0,
  previewZoom = 100,
  previewVersion = 0,
  previewTimer,
  noticeTimer,
  requestController;
const modal = $("modal");
const minZoom = 50,
  maxZoom = 250,
  zoomStep = 25;
const parts = () => ({
  project: [t("Full project"), "project.json"],
  metadata: [t("Exam details"), "meta.json"],
  questions: [t("Question bank"), "questions.jsonl"],
  style: [t("Style"), "style.json"],
  blueprint: [t("Selection blueprint"), "blueprint.json"],
  settings: [t("Output settings"), "settings.json"],
});
function note(message) {
  $("notice").textContent = message;
  $("notice").hidden = false;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => ($("notice").hidden = true), 3800);
}
function showDialog(title, ...nodes) {
  $("modal-title").textContent = title;
  $("modal-error").hidden = true;
  $("modal-body").replaceChildren(el("div", { class: "stack" }, ...nodes));
  icons(modal);
  if (!modal.open) modal.showModal();
}
function fail(error) {
  const message = error.message || String(error);
  if (modal.open) {
    $("modal-error").textContent = message;
    $("modal-error").hidden = false;
  } else note(message);
}
function action(fn) {
  return async (...args) => {
    try {
      await fn(...args);
    } catch (e) {
      fail(e);
    }
  };
}
let leaving = false;
function leaveEditor() {
  if (leaving) return;
  leaving = true;
  dirty = false;
  document.documentElement.hidden = true;
  rememberProject(null);
  location.reload();
}
async function api(...args) {
  try {
    return await request(...args);
  } catch (error) {
    if (error.status === 401) leaveEditor();
    throw error;
  }
}
function isObject(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}
function checkImageCount(count) {
  if (maxImagesPerProject > 0 && count > maxImagesPerProject)
    throw Error(t("The number of images in a project cannot exceed {limit}.", { limit: maxImagesPerProject }));
}
function checkQuestionCount(count) {
  if (maxQuestionsPerProject > 0 && count > maxQuestionsPerProject)
    throw Error(t("The number of questions in a project cannot exceed {limit}.", { limit: maxQuestionsPerProject }));
}
function normalizeTarget({ settings, blueprint }) {
  const source = settings.score_source;
  let total = settings.total_points;
  if (source === "blueprint" || (source == null && !Object.hasOwn(settings, "total_points"))) total = blueprint.total_points;
  if (source === "none" || total == null || (typeof total === "string" && !total.trim())) delete settings.total_points;
  else settings.total_points = total;
  delete settings.score_source;
  delete blueprint.total_points;
}

function shape(p) {
  if (
    !p ||
    p.version !== 1 ||
    !Array.isArray(p.questions) ||
    !p.questions.every((q) => q && typeof q === "object" && !Array.isArray(q))
  )
    throw Error(t("Check the project format and question bank array."));
  for (const k of ["metadata", "style", "settings", "blueprint", "figures"])
    if (!isObject(p[k]))
      throw Error(t("{key} must be an object.", { key: k }));
  if ("selection_presets" in p) {
    const presets = p.selection_presets;
    if (!Array.isArray(presets) || presets.some((item) =>
      !isObject(item) || typeof item.name !== "string" || !item.name.trim() ||
      !isObject(item.settings) || !isObject(item.blueprint)) ||
      new Set(presets.map(item => item.name.trim())).size !== presets.length)
      throw Error(t("Each saved selection needs a unique name, settings and a blueprint."));
  }
  if (p.metadata.title != null && typeof p.metadata.title !== "string")
    throw Error(t("The exam title must be a string."));
  normalizeTarget(p);
  for (const preset of p.selection_presets ?? []) normalizeTarget(preset);
  return p;
}
function baseName() {
  return (
    (project.metadata.title || t("Exam"))
      .replace(/[<>:"/\\|?*\u0000-\u001f]/g, "_")
      .trim()
      .slice(0, 80) || t("Exam")
  );
}
function updateHeader() {
  $("project-title").textContent =
    project.metadata.title?.trim() || t("Untitled exam");
  $("save-state").textContent = dirty
    ? t("Unsaved changes")
    : projectId
      ? t("Saved")
      : t("New project");
  const q = document.querySelector('[data-count="questions"]'),
    f = document.querySelector('[data-count="figures"]');
  if (q) q.textContent = project.questions.length;
  if (f) f.textContent = Object.keys(project.figures).length;
}
function markDirty() {
  dirty = true;
  editVersion++;
  updateHeader();
}
function touch() {
  markDirty();
  schedulePreview();
}
function ctx() {
  return {
    p: project,
    defaults,
    fonts,
    index,
    checkImageCount,
    checkQuestionCount,
    choose: (i) => (index = i),
    redraw: draw,
    touch,
    note,
    verify: action(verify),
  };
}
function buildNav() {
  $("nav").replaceChildren(
    ...tabs().map(([key, title, symbol]) => {
      const b = el(
        "button",
        {
          class:
            (tab === key ? "active " : "") + (key === "style" ? "split" : ""),
          onclick: () => {
            if (commitRaw()) {
              tab = key;
              buildNav();
              draw();
            }
          },
        },
        icon(symbol),
        title,
        ...(["questions", "figures"].includes(key)
          ? [el("span", { class: "count", "data-count": key })]
          : []),
      );
      if (tab === key) b.setAttribute("aria-current", "page");
      return b;
    }),
  );
  icons($("nav"));
  updateHeader();
}
function rawValue() {
  if (tab === "passages") return project.metadata.passages ?? {};
  if (tab === "selection")
    return { settings: project.settings, blueprint: project.blueprint };
  return project[tab];
}
function commitRaw() {
  if (!raw || !rawChanged) return true;
  try {
    const value = JSON.parse($("raw-text").value);
    if (
      tab === "questions"
        ? !Array.isArray(value)
        : !value || typeof value !== "object" || Array.isArray(value)
    )
      throw Error(t("Check the array or object format."));
    const next = { ...project };
    if (tab === "passages")
      next.metadata = { ...project.metadata, passages: value };
    else if (tab === "selection") {
      next.settings = value.settings;
      next.blueprint = value.blueprint;
    } else next[tab] = value;
    if (tab === "figures") checkImageCount(Object.keys(value).length);
    if (tab === "questions") checkQuestionCount(value.length);
    project = shape(next);
    rawChanged = false;
    $("raw-error").hidden = true;
    touch();
    return true;
  } catch (e) {
    $("raw-error").textContent = e.message;
    $("raw-error").hidden = false;
    $("raw-text").focus();
    return false;
  }
}
function draw() {
  const editor = $("editor"),
    open =
      editor.dataset.tab === tab
        ? new Set(
            [...editor.querySelectorAll("details.editor-box[open]")].map(
              (d) => d.querySelector("summary").textContent,
            ),
          )
        : new Set();
  editor.dataset.tab = tab;
  $("style-template-tools").hidden = tab !== "style";
  $("tab-title").textContent = tabs().find((entry) => entry[0] === tab)[1];
  $("form-mode").setAttribute("aria-pressed", String(!raw));
  $("raw-mode").setAttribute("aria-pressed", String(raw));
  if (raw) {
    rawChanged = false;
    const area = el("textarea", {
      id: "raw-text",
      class: "code",
      spellcheck: false,
      "aria-label": t("Raw JSON"),
      value: JSON.stringify(rawValue(), null, 2),
      oninput: () => {
        rawChanged = true;
        markDirty();
      },
    });
    editor.replaceChildren(
      panel(
        area,
        el("p", {
          id: "raw-error",
          class: "error",
          hidden: true,
          role: "alert",
        }),
        btn(
          t("Apply JSON"),
          () => {
            if (commitRaw()) {
              if (tab === "selection") area.value = JSON.stringify(rawValue(), null, 2);
              note(t("JSON applied."));
            }
          },
          "check",
        ),
      ),
    );
  } else {
    try {
      editor.replaceChildren(...drawForm(tab, ctx()));
    } catch {
      raw = true;
      draw();
      note(t("Check this section in the JSON editor."));
      return;
    }
    for (const d of editor.querySelectorAll("details.editor-box"))
      if (open.has(d.querySelector("summary").textContent)) d.open = true;
  }
  if (tab === "selection") editor.append(savedSelectionsPanel());
  icons(editor);
}

function savedSelectionsPanel() {
  const presets = project.selection_presets ?? [];
  const name = el("input", {
    required: true, placeholder: t("Selection name"), "aria-label": t("Selection name"),
    "data-draft": "selection-name",
  });
  async function saveList(next) {
    project.selection_presets = next;
    markDirty();
    draw();
    await save();
  }
  const form = el("form", { class: "preset-form" }, name,
    el("button", { type: "submit", class: "btn" }, icon("save"), t("Save current settings")));
  form.addEventListener("submit", action(async (event) => {
    event.preventDefault();
    const title = name.value.trim();
    if (!title) {
      name.value = "";
      name.reportValidity();
      return;
    }
    if (!commitRaw()) return;
    const index = presets.findIndex(item => item.name.trim() === title);
    if (index >= 0 && !confirm(t("Replace the saved selection “{name}”?", { name: title }))) return;
    const snapshot = { name: title, ...structuredClone(rawValue()) };
    const next = [...presets];
    if (index < 0) next.push(snapshot);
    else next[index] = snapshot;
    await saveList(next);
  }));
  const rows = presets.map((item) => el("li", { class: "list-item" },
    el("span", { class: "truncate preset-name", title: item.name }, item.name),
    btn(t("Apply"), () => {
      if (!commitRaw()) return;
      project.settings = structuredClone(item.settings);
      project.blueprint = structuredClone(item.blueprint);
      touch();
      draw();
      note(t("Applied “{name}”.", { name: item.name }));
    }, "check"),
    btn(t("Delete “{name}”", { name: item.name }), action(async () => {
      if (!commitRaw() || !confirm(t("Delete the saved selection “{name}”?", { name: item.name }))) return;
      await saveList(presets.filter(other => other !== item));
    }), "trash", "icon-button"),
  ));
  return panel(heading(t("Saved selections"), "sliders"), form,
    rows.length ? el("ul", { class: "preset-list", "aria-label": t("Saved selections") }, ...rows) : null);
}
function updateZoomControls() {
  const has = pages.length > 0;
  $("zoom-out").disabled = !has || previewZoom <= minZoom;
  $("zoom-in").disabled = !has || previewZoom >= maxZoom;
  $("zoom-fit").disabled = !has;
  $("zoom-fit").textContent = previewZoom + "%";
  $("zoom-fit").setAttribute(
    "aria-label",
    t("Fit page (currently {zoom}%)", { zoom: previewZoom }),
  );
  $("paper-scroll").style.setProperty(
    "--paper-scale",
    String(previewZoom / 100),
  );
}
function setZoom(percent) {
  if (!pages.length) return;
  const viewport = $("paper-scroll");
  const paper = $("paper");
  const before = paper.getBoundingClientRect();
  const bounds = viewport.getBoundingClientRect();
  const centerX = bounds.left + viewport.clientWidth / 2;
  const centerY = bounds.top + viewport.clientHeight / 2;
  previewZoom = Math.min(maxZoom, Math.max(minZoom, percent));
  updateZoomControls();
  if (previewZoom === 100 || !before.width || !before.height) {
    viewport.scrollTo(0, 0);
    return;
  }
  // Keep the same point on the paper at the center of the reading area.
  const after = paper.getBoundingClientRect();
  viewport.scrollBy(
    after.left +
      ((centerX - before.left) * after.width) / before.width -
      centerX,
    after.top +
      ((centerY - before.top) * after.height) / before.height -
      centerY,
  );
}
function displayPage() {
  const has = pages.length > 0;
  $("paper-scroll").hidden = !has;
  $("paper").hidden = !has;
  if (has) $("paper").src = "data:image/png;base64," + pages[page];
  else $("paper").removeAttribute("src");
  $("page-num").textContent = has ? page + 1 + " / " + pages.length : "—";
  $("prev").disabled = page === 0;
  $("next").disabled = page >= pages.length - 1;
  updateZoomControls();
}
function schedulePreview(delay = 950) {
  const version = ++previewVersion;
  clearTimeout(previewTimer);
  $("preview-note").hidden = false;
  $("preview-note").textContent = t("Updating preview…");
  previewTimer = setTimeout(() => preview(version), delay);
}
function requestRender(action, options = {}, signal) {
  const { selection_presets, ...activeProject } = project;
  return api("render/" + action, "POST", { project: activeProject, ...options }, signal);
}
async function preview(version) {
  requestController?.abort();
  requestController = new AbortController();
  try {
    const response = await requestRender("preview", { allow_blank: true }, requestController.signal);
    const result = await response.json();
    if (version !== previewVersion) return;
    pages = result.pages;
    page = Math.min(page, Math.max(0, pages.length - 1));
    displayPage();
    $("preview-kind").textContent =
      docNames()[
        project.settings.document === "bundle"
          ? "exam"
          : project.settings.document
      ] || t("Exam");
    $("preview-note").hidden = !result.warning;
    if (result.warning)
      $("preview-note").textContent = t("Blank preview · {reason}", {
        reason: result.warning,
      });
  } catch (e) {
    if (version !== previewVersion || e.name === "AbortError") return;
    pages = [];
    page = 0;
    displayPage();
    $("preview-note").textContent = e.message;
    $("preview-note").hidden = false;
  }
}
function rememberProject(id) {
  history.replaceState(
    null,
    "",
    location.pathname + location.search + (id ? "#project/" + id : ""),
  );
}
function replaceProject(data, id = null, rev = null) {
  project = shape(data);
  projectId = id;
  rememberProject(id);
  revision = rev;
  dirty = false;
  editVersion++;
  workspaceVersion++;
  index = 0;
  rawChanged = false;
  tab = "metadata";
  raw = false;
  pages = [];
  page = 0;
  previewZoom = 100;
  displayPage();
  buildNav();
  draw();
  schedulePreview(0);
}
function mayLeave() {
  return !dirty || confirm(t("Close this draft and discard unsaved changes?"));
}
function switchMode(value) {
  if (raw === value || !commitRaw()) return;
  raw = value;
  draw();
}
function accountDialog() {
  showDialog(
    t("Account"),
    el("p", {}, account),
    btn(t("Change password"), passwordDialog),
    btn(t("Sign out"), action(async () => {
      if (!mayLeave()) return;
      await api("auth/logout", "POST", {});
      sessionChanges?.postMessage("changed");
      leaveEditor();
    }), "user"),
  );
}
function passwordDialog() {
  const current = el("input", { type: "password", name: "current_password", autocomplete: "current-password",
    required: true, maxLength: 256 });
  const next = el("input", { type: "password", name: "new_password", autocomplete: "new-password",
    required: true, minLength: 8, maxLength: 256 });
  const confirm = el("input", { type: "password", autocomplete: "new-password", required: true, maxLength: 256 });
  const submit = el("button", { type: "submit", class: "primary" }, t("Change password"));
  const form = el("form", { class: "stack", method: "post" },
    el("input", { name: "username", autocomplete: "username", value: account, hidden: true }),
    el("label", { class: "field" }, el("span", {}, t("Current password")), current),
    el("label", { class: "field" }, el("span", {}, t("New password (8–256 characters)")), next),
    el("label", { class: "field" }, el("span", {}, t("Confirm new password")), confirm),
    submit);
  form.addEventListener("submit", action(async (event) => {
    event.preventDefault();
    if (submit.disabled) return;
    if (next.value !== confirm.value) throw Error(t("The new passwords do not match."));
    submit.disabled = true;
    try {
      await api("account/password", "PUT", { current_password: current.value, new_password: next.value });
      if (form.isConnected && modal.open) modal.close();
      note(t("Password changed."));
    } finally {
      submit.disabled = false;
    }
  }));
  showDialog(t("Change password"), form);
  modal.addEventListener("close", () => form.reset(), { once: true });
  current.focus();
}
async function save() {
  if (!commitRaw()) return;
  if (pendingSave) {
    const workspace = workspaceVersion;
    await pendingSave;
    if (workspace === workspaceVersion && dirty) return save();
    return;
  }
  $("save").disabled = true;
  pendingSave = persistProject().finally(() => {
    pendingSave = null;
    $("save").disabled = false;
  });
  return pendingSave;
}
async function persistProject() {
  const version = editVersion,
    workspace = workspaceVersion;
  const result = await (
    await api(
      projectId ? "projects/" + projectId : "projects",
      projectId ? "PUT" : "POST",
      { project, revision },
    )
  ).json();
  if (workspaceVersion === workspace) {
    projectId = result.id;
    rememberProject(projectId);
    revision = result.revision;
    dirty = editVersion !== version;
    updateHeader();
  }
  note(t("Saved to My projects."));
}
async function openProject(id) {
  return (await api(id ? "projects/" + id + "/open" : "projects/open", "POST")).json();
}
async function projects() {
  const data = await (await api("projects")).json();
  const rows = data.projects.map((item) =>
    el(
      "div",
      { class: "list-item" },
      btn(
        item.title,
        action(async () => {
          if (!mayLeave()) return;
          const saved = await openProject(item.id);
          replaceProject(saved.project, saved.id, saved.revision);
          modal.close();
        }),
        "book",
        "",
      ),
      el(
        "div",
        { class: "row-actions" },
        btn(
          t("Delete project"),
          action(async () => {
            if (
              !confirm(
                t("Delete the saved project “{name}”?", { name: item.title }),
              )
            )
              return;
            await api("projects/" + item.id, "DELETE", {
              revision: item.revision,
            });
            if (projectId === item.id) {
              projectId = null;
              rememberProject(null);
              revision = null;
              dirty = true;
              updateHeader();
            }
            await projects();
          }),
          "trash",
          "icon-button",
        ),
      ),
    ),
  );
  showDialog(
    t("My projects"),
    ...(rows.length
      ? rows
      : [el("p", { class: "empty" }, t("No saved projects."))]),
  );
}
function newDialog() {
  const start = (blank) => {
    if (!mayLeave()) return;
    const data = structuredClone(sample);
    if (blank) {
      Object.assign(data, {
        metadata: { language: "ko" },
        questions: [],
        style: {},
        blueprint: { quotas: [] },
        figures: {},
      });
    }
    replaceProject(data);
    modal.close();
  };
  showDialog(
    t("New exam"),
    btn(t("Blank exam"), () => start(true), "plus"),
    btn(t("Start from example"), () => start(false), "book"),
  );
}
async function styleTemplates() {
  if (!commitRaw()) return;
  const loading = el("p", { class: "muted" }, t("Loading…"));
  showDialog(t("My style templates"), loading);
  const { templates } = await (await api("style-templates")).json();
  if (!modal.open || !loading.isConnected) return;
  const content = [];
  if (templates.length) {
    let selected;
    const choose = field(
      t("Saved templates"),
      "",
      (id) => {
        selected = templates.find((item) => item.id === id);
        for (const button of buttons) button.disabled = !selected;
      },
      {
        choices: [
          ["", t("Choose a template")],
          ...templates.map((t) => [t.id, t.name]),
        ],
      },
    );
    const buttons = [
      btn(
        t("Apply"),
        action(async () => {
          const template = await (
            await api("style-templates/" + selected.id)
          ).json();
          if (!modal.open || !choose.isConnected) return;
          project.style = template.style;
          touch();
          draw();
          modal.close();
          note(t("Applied the style “{name}”.", { name: template.name }));
        }),
        "check",
        "primary",
      ),
      btn(
        t("Update with current style"),
        action(async () => {
          if (
            !confirm(
              t("Update “{name}” with the current style?", {
                name: selected.name,
              }),
            )
          )
            return;
          await api("style-templates/" + selected.id, "PUT", {
            style: project.style,
            revision: selected.revision,
          });
          if (modal.open && choose.isConnected) modal.close();
          note(t("Style template updated."));
        }),
        "save",
      ),
      btn(
        t("Delete"),
        action(async () => {
          if (
            !confirm(
              t("Delete the template “{name}”?", { name: selected.name }),
            )
          )
            return;
          await api("style-templates/" + selected.id, "DELETE", {
            revision: selected.revision,
          });
          if (modal.open && choose.isConnected) await styleTemplates();
        }),
        "trash",
      ),
    ];
    for (const button of buttons) button.disabled = true;
    content.push(choose, el("div", { class: "toolbar" }, ...buttons));
  }
  const name = el("input", { maxLength: 80, required: true });
  const form = el(
    "form",
    { class: "stack" },
    el(
      "label",
      { class: "field" },
      el("span", {}, t("New template name")),
      name,
    ),
    el(
      "button",
      { type: "submit", class: "btn" },
      icon("save"),
      t("Save current style"),
    ),
  );
  form.addEventListener(
    "submit",
    action(async (event) => {
      event.preventDefault();
      const submit = form.querySelector("button");
      submit.disabled = true;
      try {
        await api("style-templates", "POST", {
          name: name.value,
          style: project.style,
        });
        if (modal.open && form.isConnected) modal.close();
        note(t("Style template saved."));
      } finally {
        submit.disabled = false;
      }
    }),
  );
  showDialog(t("My style templates"), ...content, form);
}
function choosePart(key, fn) {
  return field(t("File type"), key, fn, {
    choices: Object.entries(parts()).map(([k, [name]]) => [k, name]),
  });
}
function parseBank(text) {
  try {
    const json = JSON.parse(text);
    if (Array.isArray(json)) return json;
  } catch {}
  return text.split(/\r?\n/).flatMap((line, i) => {
    if (!line.trim()) return [];
    try {
      return [JSON.parse(line)];
    } catch {
      throw Error(t("Check the JSON on line {line}.", { line: i + 1 }));
    }
  });
}
function transfer(importing) {
  if (!commitRaw()) return;
  let key = "project";
  const filename = el(
    "p",
    { class: "muted" },
    baseName() + "." + parts()[key][1],
  );
  const type = choosePart(key, (v) => {
    key = v;
    filename.textContent = baseName() + "." + parts()[key][1];
  });
  const selectedName = el("span", {
    class: "muted asset-name",
    role: "status",
  });
  const input = el("input", {
    type: "file",
    hidden: true,
    "aria-label": t("Configuration file"),
    onchange: () => {
      selectedName.textContent = input.files[0]?.name ?? "";
    },
  });
  const go = btn(
    importing ? t("Import") : t("Download"),
    action(async () => {
      if (importing) {
        const file = input.files[0];
        if (!file) throw Error(t("Choose a file."));
        if (file.size > 24 * 1024 ** 2)
          throw Error(t("The file size limit is 24 MB."));
        const text = (await file.text()).replace(/^\uFEFF/, "");
        const data = key === "questions" ? parseBank(text) : JSON.parse(text);
        if (key === "questions") checkQuestionCount(data.length);
        if (key === "project") {
          shape(data);
          checkImageCount(Object.keys(data.figures).length);
          checkQuestionCount(data.questions.length);
          if (!mayLeave()) return;
          replaceProject(data);
          dirty = true;
          updateHeader();
        } else {
          const next = { ...project, [key]: data };
          if (key === "blueprint") {
            next.settings = { ...project.settings, mode: "blueprint" };
            delete next.settings.total_points;
          } else if (key === "settings" && data?.score_source === "blueprint") {
            // Standalone legacy settings refer to the previously imported blueprint's total.
            next.blueprint = { ...project.blueprint, total_points: project.settings.total_points };
          }
          project = shape(next);
          tab = key === "blueprint" || key === "settings" ? "selection" : key;
          index = 0;
          buildNav();
          draw();
          touch();
        }
        modal.close();
        note(t("Import complete."));
      } else {
        let data = key === "project" ? project : project[key];
        if (key === "blueprint" && project.settings.total_points != null && !hasAllMatchesQuota(data))
          data = { ...data, total_points: project.settings.total_points };
        const text =
          key === "questions"
            ? data.map((q) => JSON.stringify(q)).join("\n")
            : JSON.stringify(data, null, 2);
        saveFile(
          new Blob([text + "\n"], {
            type:
              key === "questions" ? "application/x-ndjson" : "application/json",
          }),
          filename.textContent,
        );
        modal.close();
      }
    }),
    importing ? "folder-open" : "download",
    "primary",
  );
  showDialog(
    importing ? t("Import configuration") : t("Export configuration"),
    type,
    importing
      ? el(
          "div",
          { class: "import-picker" },
          input,
          btn(
            t("Choose file"),
            () => input.click(),
            "folder-open",
            "btn file-picker",
          ),
          selectedName,
        )
      : filename,
    go,
  );
}
async function verify() {
  if (!commitRaw()) return;
  showDialog(
    t("Selection results"),
    el("p", { class: "muted" }, t("Checking…")),
  );
  const r = await (await requestRender("check")).json();
  const list = r.questions.map((q) =>
    el(
      "li",
      {},
      (q.id || t("Bank position {n}", { n: q.position })) +
        " · " +
        (q.points == null
          ? t("Unassigned")
          : t("{points} pts", { points: q.points })),
    ),
  );
  showDialog(
    t("Selection results"),
    headingText(
      t("Questions: {count} · Points: {points}", {
        count: r.count,
        points: r.points,
      }),
    ),
    el(
      "p",
      { class: "muted" },
      t("Unscored: {unscored} · Missing answers: {missing}", {
        unscored: r.unscored,
        missing: r.missing_answers.length,
      }),
    ),
    el("ol", {}, ...list),
  );
}
const headingText = (t) => el("h3", {}, t);
function generate() {
  if (!commitRaw()) return;
  const go = btn(
    t("Generate and download"),
    action(async () => {
      go.disabled = true;
      go.textContent = t("Generating…");
      try {
        const name = baseName(),
          kind = project.settings.document || "exam";
        const r = await requestRender("download");
        const blob = await r.blob();
        saveFile(
          blob,
          name +
            "." +
            kind +
            (project.settings.forms && project.settings.mode !== "manifest"
              ? ".forms"
              : "") +
            (r.headers.get("content-type").includes("pdf") ? ".pdf" : ".zip"),
        );
        modal.close();
        note(t("Download started."));
      } finally {
        go.disabled = false;
        go.textContent = t("Generate and download");
      }
    }),
    "download",
    "primary",
  );
  const output = outputFields({
    ...ctx(),
    touch: () => {
      touch();
      if (tab === "selection" && !rawChanged) draw();
    },
  });
  showDialog(t("Generate exam"), fields(...output), go);
}
function applyLanguage({ language, preference }) {
  languagePreference = preference;
  $("ui-language").value = preference ?? "auto";
  if (document.documentElement.lang === language) return;
  const editor = $("editor");
  const rawInput = $("raw-text");
  const hadRawChanges = rawChanged;
  const drafts = new Map(
    [...editor.querySelectorAll("[data-draft]")].map((node) => [
      node.dataset.draft,
      node.value,
    ]),
  );
  const open = Array.from(
    editor.querySelectorAll("details"),
    (node) => node.open,
  );
  const styled = Array.from(
    editor.querySelectorAll("exam-rich-input"),
    (node) => node.view?.selection(),
  );
  setLanguage(language);
  if (!project) return;
  buildNav();
  draw();
  if (raw && rawInput) {
    const input = $("raw-text");
    input.value = rawInput.value;
    input.setSelectionRange(rawInput.selectionStart, rawInput.selectionEnd);
    rawChanged = hadRawChanges;
  }
  for (const input of editor.querySelectorAll("[data-draft]"))
    input.value = drafts.get(input.dataset.draft) ?? "";
  editor.querySelectorAll("details").forEach((node, i) => {
    node.open = open[i] ?? false;
  });
  editor.querySelectorAll("exam-rich-input").forEach((node, i) => {
    if (styled[i]) node.restoreStyled(styled[i]);
  });
  $("notice").hidden = true;
  updateZoomControls();
  schedulePreview(0);
}
async function init() {
  const language = $("ui-language");
  icons();
  sessionChanges?.addEventListener("message", leaveEditor);
  const verifySession = action(async () => {
    const session = await (await api("session")).json();
    if (session.user !== account) leaveEditor();
  });
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) verifySession();
  });
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) verifySession();
  });
  const start = await (await api("start")).json();
  sample = start.sample;
  defaults = start.defaults;
  fonts = start.fonts;
  maxImagesPerProject = start.max_images_per_project;
  maxQuestionsPerProject = start.max_questions_per_project;
  languagePreference = language.value === "auto" ? null : language.value;
  const linkedId = /^#project\/([0-9a-f]{24})$/.exec(location.hash)?.[1];
  let saved;
  if (linkedId) {
    try {
      saved = await openProject(linkedId);
    } catch (error) {
      if (error.status !== 404) throw error;
    }
  }
  if (!saved) saved = await openProject();
  if (saved) replaceProject(saved.project, saved.id, saved.revision);
  else replaceProject(structuredClone(sample));
  language.disabled = false;
  language.addEventListener(
    "change",
    action(async () => {
      language.disabled = true;
      try {
        const response = await api("preferences/language", "PUT", {
          language: language.value === "auto" ? null : language.value,
        });
        applyLanguage(await response.json());
      } finally {
        language.value = languagePreference ?? "auto";
        language.disabled = false;
      }
    }),
  );
  const handlers = {
    new: newDialog,
    projects,
    "style-templates": styleTemplates,
    account: accountDialog,
    "project-title": projects,
    save,
    generate,
    import: () => transfer(true),
    export: () => transfer(false),
    "form-mode": () => switchMode(false),
    "raw-mode": () => switchMode(true),
    refresh: () => {
      if (commitRaw()) schedulePreview(0);
    },
    "zoom-out": () => setZoom(previewZoom - zoomStep),
    "zoom-in": () => setZoom(previewZoom + zoomStep),
    "zoom-fit": () => setZoom(100),
    prev: () => {
      if (page > 0) {
        page--;
        displayPage();
        $("paper-scroll").scrollTo(0, 0);
      }
    },
    next: () => {
      if (page + 1 < pages.length) {
        page++;
        displayPage();
        $("paper-scroll").scrollTo(0, 0);
      }
    },
    "close-modal": () => modal.close(),
  };
  for (const [id, fn] of Object.entries(handlers))
    $(id).addEventListener("click", action(fn));
  document.addEventListener(
    "keydown",
    (event) => {
      if (!(event.ctrlKey || event.metaKey) || event.altKey || event.shiftKey)
        return;
      if (
        event.key.toLowerCase() !== "s" &&
        !(event.code === "KeyS" && event.key === "ㄴ")
      )
        return;
      event.preventDefault();
      event.stopPropagation();
      if (!event.repeat && !event.isComposing && !modal.open) $("save").click();
    },
    true,
  );
  window.addEventListener("beforeunload", (e) => {
    if (dirty) {
      e.preventDefault();
      e.returnValue = "";
    }
  });
}
init().catch((e) => {
  fail(e);
  $("preview-note").textContent = t("Unable to connect to the service.");
});
