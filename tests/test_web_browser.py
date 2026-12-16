import json
import os
import tempfile
import threading
import unittest
import zipfile
from contextlib import contextmanager
from importlib.util import find_spec
from pathlib import Path


@contextmanager
def workspace_page(locale="ko-KR", signed_in=True, **config):
    from playwright.sync_api import sync_playwright
    from werkzeug.serving import make_server
    from gosa.web.app import create_app

    with tempfile.TemporaryDirectory() as temp, sync_playwright() as pw:
        app = create_app({"DATABASE": str(Path(temp) / "workspace.db"), "INVITE_CODE": "", **config})
        server = make_server("127.0.0.1", 0, app, threaded=True)
        serving = threading.Thread(target=server.serve_forever, daemon=True)
        serving.start()
        browser = pw.chromium.launch(executable_path=os.environ["GOSA_BROWSER_BIN"])
        try:
            context = browser.new_context(accept_downloads=True, locale=locale)
            page = context.new_page()
            url = f"http://127.0.0.1:{server.server_port}"
            if signed_in:
                response = context.request.post(url + "/api/auth/register", headers={"X-Exam-Editor": "1"},
                                                data={"username": "ExamWriter", "password": "example-test-pass"})
                assert response.ok, response.text()
            page.goto(url)
            yield page
        finally:
            browser.close()
            server.shutdown()
            serving.join()
            server.server_close()


@unittest.skipUnless(os.environ.get("GOSA_BROWSER_BIN") and find_spec("playwright") and find_spec("flask"),
                     "browser integration requires Playwright and GOSA_BROWSER_BIN")
class BrowserTests(unittest.TestCase):
    def test_account_password_form_and_unsaved_draft(self):
        from playwright.sync_api import expect

        with workspace_page() as page:
            title = page.get_by_label("시험지 제목", exact=True)
            title.fill("작성 중인 시험지")
            page.locator("#account").click()
            modal = page.locator("#modal")
            modal.get_by_role("button", name="비밀번호 변경").click()
            modal.get_by_label("현재 비밀번호").fill("wrong-password")
            modal.get_by_label("새 비밀번호 (8~256자)", exact=True).fill("new-test-password")
            repeat = modal.get_by_label("새 비밀번호 확인", exact=True)
            repeat.fill("different-password")
            submit = modal.get_by_role("button", name="비밀번호 변경")
            submit.click()
            expect(modal.get_by_role("alert")).to_have_text("새 비밀번호가 일치하지 않습니다.")
            repeat.fill("new-test-password")
            submit.click()
            expect(modal.get_by_role("alert")).to_have_text("현재 비밀번호를 확인하세요.")
            modal.get_by_label("현재 비밀번호").fill("example-test-pass")
            submit.click()
            expect(modal).not_to_be_visible()
            expect(title).to_have_value("작성 중인 시험지")
            expect(page.locator("#notice")).to_have_text("비밀번호를 변경했습니다.")

    def test_registration_form_reports_invite_lock(self):
        from playwright.sync_api import expect

        with workspace_page(locale="en-US", signed_in=False, INVITE_CODE="Ab0XYz19") as page:
            page.get_by_role("link", name="Create an account").click()
            page.get_by_label("Username").fill("NewWriter")
            page.get_by_label("Password (at least 8 characters)").fill("example-test-pass")
            page.get_by_label("Invitation code").fill("abcd0000")
            submit = page.get_by_role("button", name="Create account and sign in")
            for _ in range(5):
                with page.expect_response("**/api/auth/register"):
                    submit.click()
            expect(submit).to_be_disabled()
            expect(page.get_by_role("alert")).to_contain_text("60 seconds")
            page.locator("#ui-language").select_option("ko")
            expect(page.get_by_role("alert")).to_contain_text("초대코드를 5회")

    def test_home_reopens_last_visited_project(self):
        from playwright.sync_api import expect

        with workspace_page(locale="en-US") as page:
            home = page.url
            title = page.get_by_label("Exam title", exact=True)
            expect(title).to_have_value("지구와 달 탐구")
            for value in ("First exam", "Second exam"):
                page.locator("#new").click()
                page.get_by_role("button", name="Blank exam").click()
                title.fill(value)
                page.locator("#save").click()
                expect(page.locator("#save-state")).to_have_text("Saved")
            second_link = page.url
            page.locator("#projects").click()
            page.get_by_role("button", name="First exam", exact=True).click()
            expect(title).to_have_value("First exam")
            for url, expected in ((home, "First exam"), (home + "#project/" + "0" * 24, "First exam"),
                                  (second_link, "Second exam"), (home, "Second exam")):
                visit = page.context.new_page()
                visit.goto(url)
                expect(visit.get_by_label("Exam title", exact=True)).to_have_value(expected)
                visit.close()

    def test_question_limit_on_add_duplicate_raw_edit_and_import(self):
        from playwright.sync_api import expect

        with workspace_page("en-US", MAX_QUESTIONS_PER_PROJECT=2) as page:
            page.get_by_role("navigation").get_by_role("button", name="Question bank").click()
            count = page.locator('[data-count="questions"]')
            expect(count).to_have_text("2")
            message = "The number of questions in a project cannot exceed 2."
            for button in ("Add question", "Duplicate"):
                page.get_by_role("button", name=button, exact=True).click()
                expect(page.locator("#notice")).to_have_text(message)
                expect(count).to_have_text("2")

            page.locator("#raw-mode").click()
            raw = page.locator("#raw-text")
            bank = json.loads(raw.input_value())
            extra = [*bank, {"prompt": "Extra"}]
            raw.fill(json.dumps(extra))
            page.get_by_role("button", name="Apply JSON").click()
            expect(page.locator("#raw-error")).to_have_text(message)
            raw.fill(json.dumps(bank))
            page.locator("#form-mode").click()

            project = page.request.get(page.url + "api/start").json()["sample"]
            project["questions"] = extra
            for key, contents in (("questions", "\n".join(map(json.dumps, extra))), ("project", json.dumps(project))):
                page.locator("#import").click()
                modal = page.locator("#modal")
                modal.get_by_label("File type").select_option(key)
                modal.get_by_label("Configuration file").set_input_files({
                    "name": "bank.jsonl" if key == "questions" else "project.json",
                    "mimeType": "application/json", "buffer": contents.encode()})
                modal.get_by_role("button", name="Import", exact=True).click()
                expect(page.locator("#modal-error")).to_have_text(message)
                expect(count).to_have_text("2")
                page.locator("#close-modal").click()
            page.once("dialog", lambda dialog: dialog.accept())
            page.get_by_role("button", name="Delete question").click()
            expect(count).to_have_text("1")
            page.get_by_role("button", name="Add question", exact=True).click()
            expect(count).to_have_text("2")

    def test_image_limit_on_upload_raw_edit_and_import(self):
        from playwright.sync_api import expect

        with workspace_page("en-US", MAX_IMAGES_PER_PROJECT=1) as page:
            nav = page.get_by_role("navigation")
            nav.get_by_role("button", name="Images").click()
            picker = page.get_by_label("Image files", exact=True)
            image = {"name": "moon-phases.svg", "mimeType": "image/svg+xml", "buffer": b"<svg/>"}
            other = {**image, "name": "another.svg"}
            message = "The number of images in a project cannot exceed 1."
            picker.set_input_files([image, other])
            expect(page.locator("#notice")).to_have_text(message)
            expect(page.locator('[data-count="figures"]')).to_have_text("1")

            page.once("dialog", lambda dialog: dialog.accept())
            picker.set_input_files(image)
            expect(page.locator("#save-state")).to_have_text("Unsaved changes")
            page.locator("#raw-mode").click()
            raw = page.locator("#raw-text")
            images = json.loads(raw.input_value())
            self.assertEqual(images, {"moon-phases.svg": "PHN2Zy8+"})
            images["another.svg"] = ""
            raw.fill(json.dumps(images))
            page.get_by_role("button", name="Apply JSON").click()
            expect(page.locator("#raw-error")).to_have_text(message)
            del images["another.svg"]
            raw.fill(json.dumps(images))
            page.locator("#form-mode").click()

            project = page.request.get(page.url + "api/start").json()["sample"]
            project["figures"]["another.svg"] = ""
            page.locator("#import").click()
            modal = page.locator("#modal")
            modal.get_by_label("Configuration file").set_input_files({
                "name": "extra.project.json", "mimeType": "application/json",
                "buffer": json.dumps(project).encode()})
            modal.get_by_role("button", name="Import", exact=True).click()
            expect(page.locator("#modal-error")).to_have_text(message)
            expect(page.locator('[data-count="figures"]')).to_have_text("1")

    def assert_labels_fit(self, page, selector):
        problems = page.locator(selector).evaluate_all("""elements => {
          const failures = [];
          const canvas = document.createElement('canvas').getContext('2d');
          for (const el of elements) {
            if (!el.checkVisibility() || !el.getClientRects().length) continue;
            const box = el.getBoundingClientRect();
            const parent = el.closest('nav, dialog, .editing')?.getBoundingClientRect();
            if (parent && (box.left < parent.left - 1 || box.right > parent.right + 1))
              failures.push(el.getAttribute('aria-label') || el.textContent);
            if (el.matches('select')) {
              const css = getComputedStyle(el);
              canvas.font = css.font;
              const text = el.selectedOptions[0].text;
              const available = el.clientWidth - parseFloat(css.paddingLeft) - parseFloat(css.paddingRight);
              if (canvas.measureText(text).width > available + 1) failures.push(text);
              continue;
            }
            const nodes = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
            while (nodes.nextNode()) {
              const node = nodes.currentNode;
              if (!node.textContent.trim()) continue;
              const range = document.createRange();
              range.selectNodeContents(node);
              const lines = [...range.getClientRects()];
              if (lines.length > 1 || lines.some(r => r.left < box.left - 1 || r.right > box.right + 1))
                failures.push(node.textContent);
            }
          }
          return failures;
        }""")
        self.assertEqual(problems, [])

    def test_menu_and_toolbar_labels_fit_on_one_line(self):
        from gosa import __version__
        from playwright.sync_api import expect

        with workspace_page(locale="en-US") as page:
            nav = page.get_by_role("navigation")
            nav.get_by_role("button", name="Selection").click()
            page.get_by_label("Document", exact=True).select_option("answer-sheet")
            expect(page.locator("#preview-kind")).to_have_text("Student answer sheet")
            for language, bank in (("en", "Question bank"), ("ko", "문제은행")):
                page.locator("#ui-language").select_option(language)
                expect(page.locator(".app-version")).to_have_text("v" + __version__)
                nav.get_by_role("button", name=bank).click()
                # Exercise the widest menu item with a five-digit count without rendering a large exam.
                page.locator('[data-count="questions"]').evaluate("el => el.textContent = '10000'")
                for width in (320, 360, 384, 385, 560, 561, 700, 701, 900, 901, 1150, 1151, 1440, 1920):
                    with self.subTest(language=language, width=width):
                        page.set_viewport_size({"width": width, "height": 900})
                        expect(page.locator(".app-version")).to_be_visible()
                        self.assert_labels_fit(page, ".brand, #nav button, #tab-title, .rail-bottom button, #preview-kind")
                page.set_viewport_size({"width": 320, "height": 900})
                page.locator("#import").click()
                self.assert_labels_fit(page, "#modal-title")
                page.locator("#close-modal").click()

    def test_english_form_labels_and_selected_options_fit(self):
        with workspace_page(locale="en-US") as page:
            nav = page.get_by_role("navigation")
            for tab in ("Selection", "Style", "Question bank"):
                nav.get_by_role("button", name=tab).click()
                if tab == "Selection":
                    page.get_by_label("Exam forms", exact=True).select_option("2")
                    page.get_by_label("Document", exact=True).select_option("answer-sheet")
                if tab == "Question bank":
                    page.get_by_text("Subquestions", exact=True).click()
                    page.get_by_role("button", name="Add subquestion", exact=True).click()
                page.locator("#editor details").evaluate_all("items => items.forEach(el => el.open = true)")
                for width in (320, 360, 465, 701, 901, 1024, 1151, 1280, 1440):
                    with self.subTest(tab=tab, width=width):
                        page.set_viewport_size({"width": width, "height": 900})
                        self.assert_labels_fit(page, "#editor :is(h3, summary, button, .check, .field > span, "
                                               ".field-label, select:not([aria-label='Question to edit']))")
                        self.assertEqual(page.evaluate("document.documentElement.scrollWidth"), width)
            page.set_viewport_size({"width": 465, "height": 900})
            page.locator("#generate").click()
            self.assert_labels_fit(page, "#modal :is(button, .field > span, select)")

    def test_signing_in_and_out_switches_language_with_the_account(self):
        from playwright.sync_api import expect

        with workspace_page(locale="en-GB", signed_in=False, INVITE_CODE="Ab0XYz19") as page:
            language = page.locator("#ui-language")
            expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
            expect(page.locator("#editor, #paper, #generate")).to_have_count(0)
            expect(language).to_have_value("auto")
            self.assertFalse(page.evaluate("performance.getEntriesByType('resource').some(r => r.name.includes('/api/'))"))
            language.select_option("ko")
            expect(page.get_by_role("heading", name="로그인")).to_be_visible()
            language.select_option("en")
            page.get_by_role("link", name="Create an account").click()
            page.get_by_label("Username").fill("ExamWriter")
            page.get_by_label("Password (at least 8 characters)").fill("example-test-pass")
            invite = page.get_by_label("Invitation code")
            invite.fill("ab0XYz19")
            page.get_by_role("button", name="Create account and sign in").click()
            expect(page.get_by_role("alert")).to_have_text("Enter a valid invitation code.")
            invite.fill("Ab0XYz19")
            page.get_by_role("button", name="Create account and sign in").click()
            expect(page.locator("#account")).to_have_text("ExamWriter")
            language.select_option("ko")
            expect(page.locator("html")).to_have_attribute("lang", "ko")
            page.get_by_label("시험지 제목", exact=True).fill("Stored exam")
            page.locator("#save").click()
            expect(page.locator("#save-state")).to_have_text("저장됨")
            link = page.url
            other = page.context.new_page()
            other.goto(link)
            expect(other.get_by_label("시험지 제목", exact=True)).to_have_value("Stored exam")
            page.locator("#account").click()
            page.get_by_role("button", name="로그아웃").click()
            for tab in (page, other):
                expect(tab.get_by_role("heading", name="Sign in")).to_be_visible()
                expect(tab.locator("#editor, #paper")).to_have_count(0)
            expect(language).to_have_value("en")
            page.goto(link)
            page.get_by_label("Username").fill("ExamWriter")
            page.get_by_label("Password", exact=True).fill("wrong-password")
            page.get_by_role("button", name="Sign in", exact=True).click()
            expect(page.get_by_role("alert")).to_have_text("Check your username or password.")
            page.get_by_label("Password", exact=True).fill("example-test-pass")
            expect(page.get_by_label("Invitation code")).to_have_count(0)
            page.get_by_role("button", name="Sign in", exact=True).click()
            expect(page.get_by_label("시험지 제목", exact=True)).to_have_value("Stored exam")
            expect(language).to_have_value("ko")
            page.context.clear_cookies(name="exam_session")
            page.locator("#refresh").click()
            expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
            expect(page.locator("#editor, #paper")).to_have_count(0)

    def test_responsive_editor_and_language_control_alignment(self):
        from playwright.sync_api import expect

        with workspace_page(locale="en-US") as page:
            nav = page.get_by_role("navigation")
            for lang, style, questions in (("en", "Style", "Question bank"), ("ko", "스타일", "문제은행")):
                page.locator("#ui-language").select_option(lang)
                expect(page.locator("html")).to_have_attribute("lang", lang)
                for tab in (style, questions):
                    nav.get_by_role("button", name=tab).click()
                    expect(page.locator("#tab-title")).to_have_text(tab)
                    for width in (320, 390, 768, 901, 1024, 1440):
                        with self.subTest(lang=lang, tab=tab, width=width):
                            page.set_viewport_size({"width": width, "height": 900})
                            bounds = page.evaluate("""() => {
                              const rect = s => document.querySelector(s).getBoundingClientRect();
                              const menu = rect('#ui-language'), rail = rect('.rail-bottom'), pane = rect('.editing');
                              const outside = [...document.querySelectorAll('.editing :is(input,textarea,select,summary,button)')]
                                .filter(el => el.checkVisibility() && el.getClientRects().length)
                                .filter(el => el.getBoundingClientRect().right > pane.right + 1 ||
                                              el.getBoundingClientRect().left < pane.left - 1);
                              return [document.documentElement.scrollWidth, menu.left >= rail.left - 1,
                                      menu.right <= rail.right + 1, outside.map(el => el.outerHTML)];
                            }""")
                            self.assertEqual(bounds, [width, True, True, []])
            first = page.get_by_label("선택지 1", exact=True)
            self.assertFalse(page.locator(".choice-row").evaluate_all(
                "rows => rows.some(row => row.innerText.split(/\\s+/).includes('null'))"))
            first.fill("Edited choice")
            first.press("Control+a")
            first.press("Control+b")
            expect(first).to_have_value("**Edited choice**")
            page.get_by_role("checkbox", name="1번 선지를 정답으로 표시").check()
            page.locator("#raw-mode").click()
            data = json.loads(page.locator("#raw-text").input_value())[0]
            self.assertEqual(data["choices"][0], "**Edited choice**")
            self.assertEqual(data["answer"], 1)
            nav.get_by_role("button", name="스타일", exact=True).click()
            page.locator("#form-mode").click()
            fill = page.get_by_label("단 채우기", exact=True)
            expect(fill).to_have_value("balanced")
            fill.select_option(label="왼쪽 우선")
            page.get_by_label("칼럼 수", exact=True).select_option("1")
            page.get_by_label("수험자 정보 열 수").fill("3")
            numbering = page.get_by_label("문제 번호 스타일")
            expect(numbering).to_have_value("padded")
            numbering.select_option("circled")
            choice_numbering = page.get_by_label("선지 번호 스타일")
            expect(choice_numbering).to_have_value("parenthesized")
            choice_numbering.select_option("dotted")
            page.get_by_text("여백과 간격", exact=True).click()
            page.get_by_label("위", exact=True).fill("23")
            spacing = page.get_by_label("수험자 정보 위 여백")
            expect(spacing).to_have_value("2.5")
            page.get_by_label("수험자 정보 위치").select_option("bottom")
            expect(spacing).to_have_value("4")
            spacing.fill("8.25")
            page.get_by_label("수험자 정보 위치").select_option("top")
            expect(spacing).to_have_value("8.25")
            page.get_by_text("글자 크기와 정렬", exact=True).click()
            page.get_by_role("combobox", name="페이지 번호", exact=True).select_option(label="가운데")
            page.get_by_role("combobox", name="꼬리말 과목명", exact=True).select_option("right")
            page.locator("#ui-language").select_option("en")
            expect(page.get_by_label("Top", exact=True)).to_be_visible()
            expect(page.get_by_label("Top", exact=True)).to_have_value("23")
            expect(page.get_by_label("Candidate field columns")).to_have_value("3")
            expect(page.get_by_label("Space above candidate fields")).to_have_value("8.25")
            expect(page.get_by_label("Column fill")).to_have_value("left-first")
            expect(page.get_by_label("Question numbering")).to_have_value("circled")
            expect(page.get_by_label("Choice numbering")).to_have_value("dotted")
            expect(page.get_by_role("combobox", name="Page numbers", exact=True)).to_have_value("center")
            page.locator("#raw-mode").click()
            style = json.loads(page.locator("#raw-text").input_value())
            self.assertEqual(style["layout"]["columns"], 1)
            self.assertEqual(style["layout"]["column_fill"], "left-first")
            self.assertEqual(style["layout"]["candidate_fields_columns"], 3)
            self.assertEqual(style["layout"]["question_number_style"], "circled")
            self.assertEqual(style["layout"]["choice_number_style"], "dotted")
            self.assertEqual(style["margins_mm"]["top"], 23)
            self.assertEqual(style["spacing_mm"]["candidate_fields_top"], 8.25)
            self.assertEqual(style["alignment"]["page_numbers"], "center")
            self.assertEqual(style["alignment"]["footer_subject"], "right")

    def test_print_typography_persists_and_resets_one_element(self):
        from playwright.sync_api import expect
        from gosa.style import TEXT_ROLES

        with workspace_page() as page:
            style = page.get_by_role("navigation").get_by_role("button", name="스타일", exact=True)
            style.click()
            page.get_by_text("글자 크기와 정렬", exact=True).click()
            target = page.get_by_label("서식 적용 대상")
            options = target.locator("option")
            self.assertEqual(set(options.evaluate_all("nodes => nodes.map(n => n.value)")), set(TEXT_ROLES))
            self.assertTrue(all(options.all_text_contents()))
            size = page.get_by_label("글자 크기 (pt)", exact=True)
            expect(size).to_have_value("10")
            size.fill("11.5")
            target.select_option("candidate_fields")
            expect(size).to_have_value("9")
            size.fill("14")
            family = page.get_by_label("글꼴", exact=True)
            family.select_option("Libertinus Serif")
            page.get_by_label("굵기", exact=True).select_option("700")
            page.get_by_label("글자 기울기").select_option("italic")
            page.get_by_label("자간 (pt)").fill("-0.2")
            page.get_by_label("글자 색상").select_option("custom")
            page.get_by_label("직접 지정한 색상", exact=True).fill("#993366")
            page.get_by_text("선 두께 (pt)", exact=True).click()
            page.get_by_label("수험자 정보 필기선").fill("0")
            page.locator("#save").click()
            expect(page.locator("#save-state")).to_have_text("저장됨")
            page.reload()
            style.click()
            page.get_by_text("글자 크기와 정렬", exact=True).click()
            target.select_option("candidate_fields")
            expect(family).to_have_value("Libertinus Serif")
            expect(size).to_have_value("14")
            page.locator("#ui-language").select_option("en")
            expect(page.get_by_label("Text element")).to_have_value("candidate_fields")
            expect(page.get_by_label("Letter spacing (pt)")).to_have_value("-0.2")
            expect(page.get_by_label("Custom color", exact=True)).to_have_value("#993366")
            page.locator("#raw-mode").click()
            saved = json.loads(page.locator("#raw-text").input_value())
            self.assertEqual(saved["font_weight"], {"candidate_fields": 700})
            self.assertEqual(saved["font_style"], {"candidate_fields": "italic"})
            page.locator("#form-mode").click()
            page.get_by_text("Typography and alignment", exact=True).click()
            page.get_by_role("button", name="Reset this text style").click()
            expect(page.get_by_label("Font size (pt)")).to_have_value("9")
            page.locator("#raw-mode").click()
            self.assertEqual(json.loads(page.locator("#raw-text").input_value()), {
                "show": {"column_divider": True}, "font_size_pt": {"body": 11.5},
                "stroke_pt": {"candidate_fields": 0},
            })

    def test_written_workspace_switches_between_stylesheet_and_custom_height(self):
        from playwright.sync_api import expect

        with workspace_page(locale="en-US") as page:
            nav = page.get_by_role("navigation")
            nav.get_by_role("button", name="Style", exact=True).click()
            page.get_by_text("Margins and spacing", exact=True).click()
            page.get_by_label("Written workspace (mm)", exact=True).fill("18.5")
            nav.get_by_role("button", name="Question bank").click()
            page.get_by_role("button", name="Add question", exact=True).click()
            height = page.get_by_label("Workspace (mm)", exact=True)
            mode = page.get_by_label("Workspace source", exact=True)
            expect(height).to_be_disabled()
            expect(height).to_have_value("18.5")
            mode.select_option("custom")
            height.fill("0")
            page.locator("#raw-mode").click()
            self.assertEqual(json.loads(page.locator("#raw-text").input_value())[1]["work_space_mm"], 0)
            page.locator("#form-mode").click()
            expect(mode).to_have_value("custom")
            mode.select_option("style")
            expect(height).to_be_disabled()
            expect(height).to_have_value("18.5")
            page.locator("#raw-mode").click()
            self.assertNotIn("work_space_mm", json.loads(page.locator("#raw-text").input_value())[1])

    def test_single_target_follows_quota_size_and_selection_mode(self):
        from playwright.sync_api import expect

        with workspace_page(locale="en-US") as page:
            page.get_by_role("navigation").get_by_role("button", name="Selection").click()
            source = page.get_by_label("Score source", exact=True)
            target = page.get_by_label("Target score", exact=True)
            blueprint = page.get_by_label("Blueprint total points", exact=True)
            expect(source).to_have_count(0)
            expect(blueprint).to_have_count(0)
            expect(target).to_be_visible()
            expect(target).to_have_value("")
            page.locator("#raw-mode").click()
            raw = page.locator("#raw-text")
            data = json.loads(raw.input_value())
            data["settings"].update(mode="blueprint", score_source="blueprint", total_points=8)
            data["blueprint"]["total_points"] = 5
            raw.fill(json.dumps(data))
            page.get_by_role("button", name="Apply JSON").click()
            normalized = json.loads(raw.input_value())
            self.assertNotIn("score_source", normalized["settings"])
            self.assertEqual(normalized["settings"]["total_points"], 5)
            self.assertNotIn("total_points", normalized["blueprint"])
            page.locator("#form-mode").click()
            quotas = page.locator(".panel").filter(has=page.get_by_role("heading", name="Selection blueprint"))
            expect(quotas.get_by_label("Target score")).to_have_value("5")
            target.fill("6")
            page.get_by_role("button", name="Add quota").click()
            size = quotas.get_by_label("Quota size").last
            size.select_option("all")
            expect(target).to_be_disabled()
            expect(target).to_have_value("")
            page.locator("#save").click()
            expect(page.locator("#save-state")).to_have_text("Saved")
            page.reload()
            page.get_by_role("navigation").get_by_role("button", name="Selection").click()
            expect(target).to_be_disabled()
            size.select_option("fixed")
            expect(target).to_be_enabled()
            expect(target).to_have_value("6")
            count = quotas.get_by_label("Question count").last
            count.fill("0")
            expect(target).to_be_disabled()
            count.press("Tab")
            size.select_option("fixed")
            target.fill("")
            page.locator("#raw-mode").click()
            selection = json.loads(raw.input_value())
            self.assertNotIn("total_points", selection["settings"])
            self.assertNotIn("score_source", selection["settings"])
            self.assertNotIn("total_points", selection["blueprint"])
            page.locator("#form-mode").click()
            mode = page.get_by_label("Question selection", exact=True)
            mode.select_option("random")
            expect(target).to_be_enabled()
            expect(target).to_have_value("")
            mode.select_option("manifest")
            expect(target).to_be_hidden()
            fmt = page.locator("#editor").get_by_label("File format", exact=True)
            dpi = page.locator("#editor").get_by_label("PNG resolution (DPI)", exact=True)
            expect(dpi).to_be_hidden()
            fmt.select_option("png")
            dpi.fill("96")
            page.locator("#generate").click()
            modal = page.locator("#modal")
            modal.get_by_label("File format").select_option("pdf")
            expect(modal.get_by_label("PNG resolution (DPI)")).to_be_hidden()
            page.locator("#close-modal").click()
            fmt.select_option("png")
            expect(dpi).to_have_value("96")

    def test_standalone_blueprint_round_trips_the_effective_target(self):
        from playwright.sync_api import expect

        with workspace_page(locale="en-US") as page:
            modal = page.locator("#modal")
            target = page.get_by_label("Target score", exact=True)

            def import_plan(plan):
                page.locator("#import").click()
                modal.get_by_label("File type").select_option("blueprint")
                modal.locator('input[type="file"]').set_input_files({
                    "name": "quiz.blueprint.json", "mimeType": "application/json", "buffer": json.dumps(plan).encode()})
                modal.get_by_role("button", name="Import", exact=True).click()
                expect(modal).to_be_hidden()

            def export_plan():
                page.locator("#export").click()
                modal.get_by_label("File type").select_option("blueprint")
                with page.expect_download() as download:
                    modal.get_by_role("button", name="Download", exact=True).click()
                return json.loads(download.value.path().read_bytes())

            import_plan({"quotas": [{"count": 2}], "total_points": 100})
            expect(page.get_by_label("Question selection")).to_have_value("blueprint")
            expect(target).to_have_value("100")
            target.fill("0")
            self.assertEqual(export_plan()["total_points"], 0)
            page.get_by_label("Quota size").select_option("all")
            self.assertNotIn("total_points", export_plan())
            page.get_by_label("Quota size").select_option("fixed")
            expect(target).to_have_value("0")
            import_plan({"quotas": [{"count": 1}]})
            expect(target).to_have_value("")
            self.assertNotIn("total_points", export_plan())

    def test_quota_filters_use_project_values_and_print_options_are_independent(self):
        from playwright.sync_api import expect

        with workspace_page(locale="en-US") as page:
            nav = page.get_by_role("navigation")
            nav.get_by_role("button", name="Question bank").click()
            raw = page.locator("#raw-text")
            page.locator("#raw-mode").click()
            questions = [{"id": "A", "prompt": "Alpha", "unit": " Light ", "difficulty": "Easy"},
                         {"id": "B", "prompt": "Beta", "unit": "Light", "difficulty": "Hard"},
                         {"id": "C", "prompt": "Gamma", "unit": "Sound", "difficulty": "Hard"},
                         {"id": "D", "prompt": "Delta"}]
            raw.fill(json.dumps(questions))
            page.locator("#form-mode").click()
            nav.get_by_role("button", name="Selection").click()
            page.locator("#raw-mode").click()
            raw.fill(json.dumps({"settings": {"mode": "blueprint"},
                                 "blueprint": {"quotas": [{"count": 2, "match": {"unit": "Old unit"}}]}}))
            page.locator("#form-mode").click()
            page.get_by_label("Unit · Old unit", exact=True).click()
            units = page.get_by_role("group", name="Unit", exact=True)
            expect(units.get_by_role("checkbox")).to_have_count(3)
            old = units.get_by_role("checkbox", name="Old unit 0")
            expect(old).to_be_checked()
            old.uncheck()
            units.get_by_role("checkbox", name="Light 2").check()
            units.get_by_role("checkbox", name="Sound 1").check()
            page.get_by_role("heading", name="Selection blueprint").click()
            expect(units).to_be_hidden()
            page.get_by_label("Difficulty · All", exact=True).click()
            hard = page.get_by_role("checkbox", name="Hard 2")
            hard.check()
            hard.press("Escape")
            expect(page.get_by_label("Difficulty · Hard", exact=True)).to_be_focused()
            page.locator("#raw-mode").click()
            match = json.loads(raw.input_value())["blueprint"]["quotas"][0]["match"]
            self.assertEqual(match, {"unit": ["Light", "Sound"], "difficulty": "Hard"})
            page.locator("#form-mode").click()
            count = page.get_by_label("Question count", exact=True)
            size = page.get_by_label("Quota size", exact=True)
            for value in ("0", ""):
                size.select_option("fixed")
                count.fill(value)
                page.get_by_role("button", name="Check selection").click()
                expect(page.locator("#modal")).to_be_visible()
                expect(page.locator("#modal li")).to_have_count(2)
                self.assertEqual({s.split(" · ")[0] for s in page.locator("#modal li").all_text_contents()}, {"B", "C"})
                page.locator("#close-modal").click()
                expect(size).to_have_value("all")
                expect(count).to_be_hidden()

            page.get_by_label("Unit · 2 selected", exact=True).click()
            for option in units.get_by_role("checkbox").all():
                option.uncheck()
            page.locator("#raw-mode").click()
            self.assertEqual(json.loads(raw.input_value())["blueprint"]["quotas"][0]["match"], {"difficulty": "Hard"})
            page.locator("#form-mode").click()
            nav.get_by_role("button", name="Style").click()
            page.get_by_text("Visibility", exact=True).click()
            unit_switch = page.get_by_role("checkbox", name="Unit above question")
            level_switch = page.get_by_role("checkbox", name="Difficulty above question")
            expect(unit_switch).not_to_be_checked()
            expect(level_switch).not_to_be_checked()
            unit_switch.check()
            expect(level_switch).not_to_be_checked()
            level_switch.check()
            page.locator("#raw-mode").click()
            show = json.loads(raw.input_value())["show"]
            self.assertTrue(show["unit"] and show["difficulty"])

    def test_saved_selections_restore_settings_and_blueprint_after_reload(self):
        from playwright.sync_api import expect

        with workspace_page(locale="en-US") as page:
            page.on("dialog", lambda dialog: dialog.accept())
            selection = page.get_by_role("navigation").get_by_role("button", name="Selection")
            selection.click()
            page.locator("#raw-mode").click()
            raw = page.locator("#raw-text")
            original = {"settings": {"mode": "blueprint", "seed": 31, "forms": 2, "shuffle_choices": False,
                                     "document": "answer-sheet", "format": "png", "dpi": 90},
                        "blueprint": {"quotas": [{"match": {}}]}}
            raw.fill(json.dumps(original))
            name = page.get_by_label("Selection name", exact=True)
            save = page.get_by_role("button", name="Save current settings")
            name.fill("Short quiz")
            with page.expect_response(lambda r: r.url.endswith("/api/projects") and r.status == 201):
                save.click()
            row = page.get_by_role("listitem").filter(has_text="Short quiz")
            expect(row).to_be_visible()

            page.locator("#form-mode").click()
            page.get_by_label("Random seed", exact=True).fill("77")
            page.get_by_label("Quota size", exact=True).select_option("fixed")
            page.get_by_label("Question count", exact=True).fill("2")
            name.fill("Long quiz")
            with page.expect_response(lambda r: "/api/projects/" in r.url and r.request.method == "PUT" and r.ok):
                save.click()
            row.get_by_role("button", name="Apply").click()
            expect(page.get_by_label("Quota size", exact=True)).to_have_value("all")
            expect(page.get_by_label("Question count", exact=True)).to_be_hidden()
            page.locator("#raw-mode").click()
            self.assertEqual(json.loads(raw.input_value()), original)
            raw.fill("{")
            name.fill("Invalid")
            save.click()
            expect(page.locator("#raw-error")).to_be_visible()
            self.assertEqual(page.get_by_role("listitem").filter(has_text="Invalid").count(), 0)
            raw.fill(json.dumps(original))
            page.locator("#form-mode").click()

            page.reload()
            selection.click()
            row.get_by_role("button", name="Apply").click()
            expect(page.get_by_label("Random seed", exact=True)).to_have_value("31")
            second = page.get_by_role("listitem").filter(has_text="Long quiz")
            second.get_by_role("button", name="Apply").click()
            expect(page.get_by_label("Question count", exact=True)).to_have_value("2")
            page.get_by_label("Random seed", exact=True).fill("81")
            name.fill("Long quiz")
            with page.expect_response(lambda r: "/api/projects/" in r.url and r.request.method == "PUT" and r.ok):
                save.click()
            with page.expect_response(lambda r: "/api/projects/" in r.url and r.request.method == "PUT" and r.ok):
                row.get_by_role("button", name="Delete “Short quiz”").click()
            page.reload()
            selection.click()
            expect(row).to_have_count(0)
            second.get_by_role("button", name="Apply").click()
            expect(page.get_by_label("Random seed", exact=True)).to_have_value("81")

    def test_saved_selection_survives_full_project_export_and_import(self):
        from playwright.sync_api import expect

        with workspace_page() as page:
            page.on("dialog", lambda dialog: dialog.accept())
            selection = page.get_by_role("navigation").get_by_role("button", name="출제 설정")
            selection.click()
            page.get_by_label("문항 선택").select_option("range")
            page.get_by_label("범위", exact=True).fill("1,3")
            page.get_by_label("설정 이름").fill("홀수")
            page.get_by_role("button", name="현재 설정 저장").click()
            page.get_by_label("문항 선택").select_option("all")
            modal = page.locator("#modal")
            page.locator("#export").click()
            with page.expect_download() as download:
                modal.get_by_role("button", name="내려받기", exact=True).click()
            contents = download.value.path().read_bytes()
            saved, = json.loads(contents)["selection_presets"]
            self.assertEqual(saved["name"], "홀수")
            self.assertEqual(saved["settings"]["range"], "1,3")
            page.locator("#new").click()
            modal.get_by_role("button", name="빈 시험지").click()
            selection.click()
            expect(page.get_by_role("heading", name="저장된 출제 설정")).to_be_visible()
            expect(page.get_by_text("홀수", exact=True)).to_have_count(0)
            page.locator("#import").click()
            modal.locator('input[type="file"]').set_input_files({
                "name": "quiz.project.json", "mimeType": "application/json", "buffer": contents})
            modal.get_by_role("button", name="불러오기", exact=True).click()
            selection.click()
            page.get_by_role("listitem").filter(has_text="홀수").get_by_role("button", name="적용").click()
            expect(page.get_by_label("범위", exact=True)).to_have_value("1,3")

    def test_switch_language_preserves_drafts_and_print_language(self):
        from playwright.sync_api import expect

        with workspace_page() as page:
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            title = "문제은행"
            page.get_by_label("시험지 제목", exact=True).fill(title)
            title_editor = page.get_by_role("group", name="시험지 제목 편집기", exact=True)
            title_editor.get_by_role("button", name="스타일", exact=True).click()
            expect(title_editor.locator(".cm-content")).to_have_text(title)
            page.get_by_label("새 수험자 항목").fill("작성 중")
            language = page.locator("#ui-language")
            language.select_option("en")
            expect(page.locator("html")).to_have_attribute("lang", "en")
            title_editor = page.get_by_role("group", name="Exam title editor", exact=True)
            expect(title_editor.locator(".cm-content")).to_have_text(title)
            title_editor.get_by_role("button", name="Source", exact=True).click()
            expect(page.get_by_label("Exam title", exact=True)).to_have_value(title)
            expect(page.get_by_label("New candidate field")).to_have_value("작성 중")
            expect(page.get_by_label("Print language")).to_have_value("ko")
            expect(page.get_by_role("button", name="Generate exam", exact=True)).to_be_visible()
            page.get_by_role("button", name="JSON", exact=True).click()
            raw = page.get_by_label("Raw JSON")
            meta = json.loads(raw.input_value())
            raw.fill('{"unfinished":')
            language.select_option("ko")
            expect(page.get_by_label("원본 JSON")).to_have_value('{"unfinished":')
            page.get_by_role("button", name="폼 편집").click()
            expect(page.locator("#raw-error")).to_be_visible()
            page.get_by_label("원본 JSON").fill(json.dumps(meta, ensure_ascii=False))
            language.select_option("en")
            page.get_by_role("button", name="Form", exact=True).click()
            expect(page.get_by_label("Exam title", exact=True)).to_have_value(title)
            nav = page.get_by_role("navigation")
            for label in ("Question bank", "Shared passages", "Images", "Style", "Selection"):
                nav.get_by_role("button", name=label).click()
                expect(page.locator("#tab-title")).to_have_text(label)
                expect(page.locator("#form-mode")).to_have_attribute("aria-pressed", "true")
            page.get_by_label("Question selection").select_option("range")
            page.get_by_label("Range", exact=True).fill("9999")
            expect(page.locator("#preview-note")).to_contain_text("Blank preview · Enter a range")
            page.locator("#save").click()
            expect(page.locator("#save-state")).to_have_text("Saved")
            other = page.context.new_page()
            other.goto(page.url)
            expect(other.get_by_role("heading", name="Exam details")).to_be_visible()
            expect(other.get_by_label("Interface language")).to_have_value("en")
            self.assertEqual(errors, [])

    def test_edit_compound_question_download_forms_and_replay(self):
        from playwright.sync_api import expect

        with workspace_page() as page:
            nav = page.get_by_role("navigation")
            modal = page.locator("#modal")
            nav.get_by_role("button", name="문제은행").click()
            page.get_by_text("선지 설정", exact=True).click()
            page.get_by_label("선지 배치", exact=True).select_option("two-column")
            page.get_by_text("선지 1 설정", exact=True).click()
            page.get_by_label("선지 ID", exact=True).first.fill("first-option")
            expect(page.get_by_label("순서 고정", exact=True)).to_have_count(0)
            page.get_by_text("소문항", exact=True).click()
            page.get_by_role("button", name="소문항 추가").click()
            page.get_by_label("문제", exact=True).nth(1).fill("Explain your choice.")
            page.get_by_label("모범 답안", exact=True).fill("A model answer.")
            page.locator("#raw-mode").click()
            q = json.loads(page.locator("#raw-text").input_value())[0]
            self.assertEqual(q["choice_layout"], "two-column")
            self.assertEqual(q["choices"][0]["id"], "first-option")
            self.assertEqual(q["subquestions"][0]["prompt"], "Explain your choice.")
            page.locator("#form-mode").click()
            nav.get_by_role("button", name="출제 설정").click()
            page.get_by_label("시험지 유형").select_option("2")
            expect(page.get_by_label("유형별 선지 순서 변경")).to_have_count(0)
            page.locator("#raw-mode").click()
            raw = page.locator("#raw-text")
            selection = json.loads(raw.input_value())
            selection["settings"]["shuffle_choices"] = True
            raw.fill(json.dumps(selection))
            page.locator("#form-mode").click()
            page.locator("#generate").click()
            with page.expect_download() as batch:
                modal.get_by_role("button", name="생성 후 내려받기").click()
            with zipfile.ZipFile(batch.value.path()) as archive:
                self.assertIn("A/exam.pdf", archive.namelist())
                self.assertIn("B/exam.pdf", archive.namelist())
                manifest = archive.read("B/form.manifest.json")
                row = next(q for q in json.loads(manifest)["questions"] if q["position"] == 1)
                ids = [choice.get("id", str(i)) if isinstance(choice, dict) else str(i)
                       for i, choice in enumerate(q["choices"], 1)]
                self.assertEqual(row["choices"], ids)
            page.get_by_label("문항 선택", exact=True).select_option("manifest")
            picker = page.get_by_role("button", name="순서 파일 선택")
            expect(picker.locator("svg")).to_be_visible()
            def choose_manifest(contents):
                with page.expect_file_chooser() as chooser:
                    picker.click()
                chooser.value.set_files({"name": "form.manifest.json", "mimeType": "application/json", "buffer": contents})
            choose_manifest(b"{")
            expect(page.get_by_role("alert").filter(has_text="JSON")).to_be_visible()
            choose_manifest(manifest)
            expect(page.get_by_text("form.manifest.json", exact=True)).to_be_visible()
            expect(page.get_by_text("B형 순서 파일", exact=True)).to_be_visible()
            expect(page.get_by_role("alert").filter(has_text="JSON")).to_be_hidden()
            page.get_by_role("button", name="출제 결과 확인").click()
            expect(modal.locator("ol li").first).to_be_visible()
            page.keyboard.press("Escape")
            page.locator("#generate").click()
            with page.expect_download() as replay:
                modal.get_by_role("button", name="생성 후 내려받기").click()
            self.assertTrue(replay.value.path().read_bytes().startswith(b"%PDF"))

    def test_save_and_apply_account_styles_to_an_untitled_form(self):
        from playwright.sync_api import expect

        with workspace_page() as page:
            nav = page.get_by_role("navigation")
            modal = page.locator("#modal")
            nav.get_by_role("button", name="스타일", exact=True).click()
            page.locator("#raw-mode").click()
            style = {"layout": {"columns": 1}, "show": {"points": False}}
            page.locator("#raw-text").fill(json.dumps(style))
            page.get_by_role("button", name="내 스타일 템플릿").click()
            modal.get_by_label("새 템플릿 이름").fill("단답형")
            modal.get_by_role("button", name="현재 스타일 저장").click()
            expect(modal).not_to_be_visible()

            page.locator("#new").click()
            page.once("dialog", lambda dialog: dialog.accept())
            modal.get_by_role("button", name="빈 시험지").click()
            expect(page.get_by_label("시험지 제목", exact=True)).to_have_value("")
            nav.get_by_role("button", name="스타일", exact=True).click()
            page.get_by_role("button", name="내 스타일 템플릿").click()
            modal.get_by_label("저장된 템플릿").select_option(label="단답형")
            modal.get_by_role("button", name="적용", exact=True).click()
            expect(page.get_by_label("칼럼 수", exact=True)).to_have_value("1")
            page.locator("#raw-mode").click()
            self.assertEqual(json.loads(page.locator("#raw-text").input_value()), style)
            page.locator("#generate").click()
            with page.expect_download() as download:
                modal.get_by_role("button", name="생성 후 내려받기").click()
            self.assertEqual(download.value.suggested_filename, "시험지.exam.pdf")
            self.assertTrue(download.value.path().read_bytes().startswith(b"%PDF"))

            nav.get_by_role("button", name="문제은행").click()
            page.locator("#raw-text").fill('[{"prompt":"Draft","choices":[""]}]')
            page.get_by_role("button", name="JSON 적용").click()
            expect(page.locator("#preview-note")).to_contain_text("빈 양식 미리보기")
            expect(page.locator("#paper")).to_be_visible()
            page.locator("#generate").click()
            modal.get_by_role("button", name="생성 후 내려받기").click()
            expect(page.locator("#modal-error")).to_contain_text("1번 문항")

    def test_preview_zoom_fits_scrolls_and_survives_page_changes(self):
        from playwright.sync_api import expect

        with workspace_page() as page:
            requests = []
            page.on("request", lambda r: requests.append(r.url) if r.url.endswith("/render/preview") else None)
            page.get_by_role("navigation").get_by_role("button", name="문제은행").click()
            page.locator("#raw-mode").click()
            page.locator("#raw-text").fill(json.dumps([
                {"prompt": "Page one"}, {"prompt": "Page two", "page_break_before": True},
            ]))
            page.get_by_role("button", name="JSON 적용").click()
            expect(page.locator("#page-num")).to_have_text("1 / 2")
            paper = page.locator("#paper")
            viewport = page.locator("#paper-scroll")
            zoom_in = page.get_by_role("button", name="확대", exact=True)
            zoom_out = page.get_by_role("button", name="축소", exact=True)
            fit = page.locator("#zoom-fit")
            for width, height in [(1440, 900), (390, 844)]:
                with self.subTest(width=width):
                    page.set_viewport_size({"width": width, "height": height})
                    original = paper.bounding_box()["width"]
                    viewport_height = viewport.bounding_box()["height"]
                    render_count = len(requests)
                    for _ in range(6):
                        zoom_in.click()
                    expect(fit).to_have_text("250%")
                    expect(zoom_in).to_be_disabled()
                    self.assertAlmostEqual(paper.bounding_box()["width"], 2.5 * original, delta=1)
                    self.assertAlmostEqual(viewport.bounding_box()["height"], viewport_height, delta=1)
                    viewport.evaluate("el => el.scrollTo(el.scrollWidth, el.scrollHeight)")
                    right, bottom = viewport.evaluate("el => [el.scrollLeft, el.scrollTop]")
                    self.assertGreater(min(right, bottom), 0)
                    self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width)
                    page.locator("#next").click()
                    expect(page.locator("#page-num")).to_have_text("2 / 2")
                    expect(fit).to_have_text("250%")
                    self.assertEqual(viewport.evaluate("el => el.scrollTop"), 0)
                    page.locator("#prev").click()
                    fit.click()
                    zoom_out.click()
                    zoom_out.click()
                    expect(fit).to_have_text("50%")
                    expect(zoom_out).to_be_disabled()
                    self.assertAlmostEqual(paper.bounding_box()["width"], original / 2, delta=1)
                    fit.click()
                    expect(fit).to_have_text("100%")
                    self.assertAlmostEqual(paper.bounding_box()["width"], original, delta=1)
                    self.assertEqual(len(requests), render_count)
            zoom_in.click()
            with page.expect_response("**/api/render/preview"):
                page.locator("#refresh").click()
            expect(page.locator("#preview-note")).to_be_hidden()
            expect(fit).to_have_text("125%")

    def test_markdown_editing_shortcuts_and_formula_round_trip(self):
        from playwright.sync_api import expect

        with workspace_page() as page:
            page.get_by_role("navigation").get_by_role("button", name="문제은행").click()
            field = page.get_by_role("group", name="문제 편집기", exact=True)
            raw = field.get_by_role("textbox")
            raw.fill("속력")
            raw.press("Control+a")
            raw.press("Control+b")
            expect(raw).to_have_value("**속력**")
            expression = r"**속력** $v=\frac{d}{t}$"
            raw.fill(expression)
            field.get_by_role("button", name="스타일", exact=True).click()
            expect(field.locator(".md-bold")).to_contain_text("속력")
            expect(field.locator("math")).to_be_visible()
            field.locator("math").click()
            expect(field.locator(".md-code")).to_have_text(r"$v=\frac{d}{t}$")
            editor = field.get_by_role("textbox")
            editor.press("Control+End")
            page.keyboard.insert_text(" 거리")
            editor.press("Control+Shift+ArrowLeft")
            editor.press("Control+i")
            expect(field.locator(".md-italic")).to_contain_text("거리")
            field.get_by_role("button", name="원문", exact=True).click()
            expect(raw).to_have_value(expression + " *거리*")
            raw.fill("print('$literal$')")
            raw.press("Control+a")
            raw.press("Control+Shift+c")
            code = "```\nprint('$literal$')\n```"
            expect(raw).to_have_value(code)
            field.get_by_role("button", name="스타일", exact=True).click()
            expect(field.locator(".md-code-line").nth(1)).to_have_text("print('$literal$')")
            expect(field.locator("math")).to_have_count(0)
            page.locator("#raw-mode").click()
            self.assertEqual(json.loads(page.locator("#raw-text").input_value())[0]["prompt"], code)

    def test_floating_formatting_keeps_fields_in_place(self):
        from playwright.sync_api import expect

        with workspace_page(locale="en-US") as page:
            page.get_by_role("navigation").get_by_role("button", name="Question bank").click()
            next_field = page.get_by_label("Choice 2", exact=True)
            for width in (320, 1024):
                page.set_viewport_size({"width": width, "height": 760})
                for label in ("Prompt", "Choice 1"):
                    with self.subTest(width=width, field=label):
                        field = page.get_by_role("group", name=f"{label} editor", exact=True)
                        source = field.get_by_role("textbox")
                        bar = field.locator(".format-palette")
                        top = next_field.evaluate("el => el.getBoundingClientRect().top + scrollY")
                        source.focus()
                        expect(bar).to_be_visible()
                        self.assertAlmostEqual(next_field.evaluate("el => el.getBoundingClientRect().top + scrollY"), top)
                        box = bar.bounding_box()
                        self.assertGreaterEqual(min(box["x"], box["y"]), 0)
                        self.assertLessEqual(box["x"] + box["width"], width)
                        self.assertLessEqual(box["y"] + box["height"], 760)
                        source.press("Control+a")
                        field.get_by_role("button", name="Bold", exact=True).click()
                        field.get_by_role("button", name="Italic", exact=True).focus()
                        page.keyboard.press("Escape")
                        expect(bar).to_be_hidden()
                        expect(source).to_be_focused()
                        next_field.focus()
                        expect(field.locator(".format-palette")).to_be_hidden()

    def test_save_shortcut_from_source_styled_and_json_editors(self):
        from playwright.sync_api import expect

        with workspace_page(locale="en-US") as page:
            title = page.get_by_label("Exam title", exact=True)
            title.fill("Draft")
            with page.expect_response(lambda r: r.url.endswith("/api/projects") and r.request.method == "POST"):
                title.press("Control+s")
            expect(page.locator("#save-state")).to_have_text("Saved")
            field = page.get_by_role("group", name="Exam title editor", exact=True)
            field.get_by_role("button", name="Styled", exact=True).click()
            styled = field.get_by_role("textbox")
            styled.press("End")
            page.keyboard.insert_text(" two")
            with page.expect_response(lambda r: "/api/projects/" in r.url and r.request.method == "PUT"):
                styled.press("Meta+s")
            expect(page.locator("#save-state")).to_have_text("Saved")
            page.locator("#raw-mode").click()
            raw = page.get_by_label("Raw JSON", exact=True)
            meta = json.loads(raw.input_value())
            self.assertEqual(meta["title"], "Draft two")
            raw.fill("{")
            raw.press("Control+s")
            expect(page.locator("#raw-error")).to_be_visible()
            expect(raw).to_have_value("{")
            meta["title"] = "Final draft"
            raw.fill(json.dumps(meta))
            with page.expect_response(lambda r: "/api/projects/" in r.url and r.request.method == "PUT"):
                raw.press("Control+s")
            expect(page.locator("#save-state")).to_have_text("Saved")
            page.reload()
            expect(page.get_by_label("Exam title", exact=True)).to_have_value("Final draft")

    def test_workspace_editors_and_portable_filenames(self):
        from playwright.sync_api import expect

        with workspace_page() as page:
            expect(page.locator("#paper")).to_be_visible()
            page.get_by_label("시험지 제목", exact=True).fill("Physics")
            page.locator("#raw-mode").click()
            raw = page.locator("#raw-text")
            meta = json.loads(raw.input_value())
            self.assertEqual(meta["title"], "Physics")
            raw.fill("{")
            page.locator("#form-mode").click()
            expect(page.locator("#raw-error")).to_be_visible()
            meta["title"] = "Chemistry"
            raw.fill(json.dumps(meta))
            page.locator("#form-mode").click()
            expect(page.get_by_label("시험지 제목", exact=True)).to_have_value("Chemistry")

            modal = page.locator("#modal")
            for kind, suffix in (("metadata", "meta.json"), ("questions", "questions.jsonl"),
                                 ("style", "style.json"), ("blueprint", "blueprint.json"),
                                 ("settings", "settings.json"), ("project", "project.json")):
                page.locator("#export").click()
                modal.get_by_label("파일 종류").select_option(kind)
                with page.expect_download() as download:
                    modal.get_by_role("button", name="내려받기", exact=True).click()
                self.assertEqual(download.value.suggested_filename, f"Chemistry.{suffix}")
                if kind == "project":
                    full = json.loads(download.value.path().read_text(encoding="utf-8"))
                    self.assertEqual(full["metadata"], meta)
                    self.assertTrue(full["figures"])

            page.locator("#import").click()
            modal.get_by_label("파일 종류").select_option("questions")
            with page.expect_file_chooser() as file_chooser:
                modal.get_by_role("button", name="파일 선택").press("Enter")
            file_chooser.value.set_files({
                "name": "old-bank.data", "mimeType": "text/plain",
                "buffer": b'{"prompt":"Trial one"}\n{"prompt":"Trial two"}',
            })
            expect(modal.get_by_role("status")).to_have_text("old-bank.data")
            modal.get_by_role("button", name="불러오기", exact=True).click()
            expect(page.get_by_label("문제", exact=True)).to_have_value("Trial one")
            page.get_by_text("지문 및 자료", exact=True).click()
            page.get_by_text("본문 블록", exact=True).click()
            page.get_by_label("추가할 블록 종류").select_option("table")
            page.get_by_role("button", name="블록 추가").click()
            page.get_by_role("button", name="열 추가", exact=True).click()
            page.get_by_label("2행 3열", exact=True).fill("42")
            page.locator("#raw-mode").click()
            self.assertEqual(json.loads(raw.input_value())[0]["blocks"][0]["rows"][1][2], "42")

            page.locator("#new").click()
            page.once("dialog", lambda dialog: dialog.accept())
            modal.get_by_role("button", name="빈 시험지").click()
            expect(page.locator('[data-count="questions"]')).to_have_text("0")
            expect(page.locator("#paper")).to_be_visible()
            page.locator("#generate").click()
            with page.expect_download() as download:
                modal.get_by_role("button", name="생성 후 내려받기").click()
            self.assertTrue(download.value.path().read_bytes().startswith(b"%PDF"))

            page.get_by_role("navigation").get_by_role("button", name="이미지").click()
            picker = page.get_by_role("button", name="이미지 선택")
            picker.focus()
            with page.expect_file_chooser() as chooser:
                picker.press("Enter")
            self.assertTrue(chooser.value.is_multiple())
            chooser.value.set_files(Path(__file__).resolve().parents[1] / "examples/figures/moon-phases.svg")
            expect(page.get_by_text("moon-phases.svg", exact=True)).to_be_visible()
