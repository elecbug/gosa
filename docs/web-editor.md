# Web editor

[Home](../README.md) · [Korean](web-editor.kr.md)

## Interface and print language

Sign in or create an account to open the web editor. The editor first uses the language saved to your account. With **Browser language** selected, it uses the first supported language in your browser’s preference list (English or Korean). If neither appears, it opens in Korean. Change the selector beside **My projects** at any time. A signed-in choice follows your account across devices. A signed-out choice is remembered separately in that browser.

Set **Exam details → Print language** to change labels on the printed paper. Switching the interface preserves your exam text and ongoing edits.

## Edit an exam

1. Open **Exam details** to enter the exam title, candidate fields and sections. Each section can have its own title and column count.
2. In **Question bank**, enter the prompt, response type, points and answer. For multiple choice, tick each correct choice. Focus a choice to access its formatting tools. Open **Choice settings** for layout and **Choice 1 settings** for a choice ID or content blocks. Use **Passage and materials** for a passage, image or table, and **Subquestions** for a multipart question. **Classification and layout** controls section assignment, column breaks and full-width questions.
3. Use **Form** for labeled inputs and checkboxes. Use **JSON** to edit the current section’s source and **Apply JSON** to apply it. Invalid JSON stays editable. Printable text fields have **Source** and **Styled** views of the same Markdown. Focus the text to show its floating formatting toolbar, or use the keyboard shortcuts in either view. Press Escape to dismiss the toolbar. Click a rendered equation to edit its LaTeX.
4. In **Style → Page layout**, use **Column fill** to choose **Balance heights** (default) or **Fill left column first** for two-column sections. Set **Question numbering** and **Choice numbering** independently. For example, print questions as 01, 02 and choices as ①, ②. **Candidate field columns** sets the number of fields per row on the exam and student answer sheet. This section also controls question columns, choice layout, candidate field position and image width. Expand **Visibility**, **Margins and spacing**, **Typography and alignment** or **Colors** for detailed settings.

In **Style → Margins and spacing → Space above candidate fields**, enter a gap in millimeters. You can enter zero or a decimal. Clear the field to restore the default of 2.5 mm at the top or 4 mm at the bottom.

Under **Style → Typography and alignment → Text element**, select **Body text** for the base style, then choose **Candidate fields**, **Question number** or another element to customize it. Set **Font family**, **Font size (pt)**, **Weight**, **Font style**, **Letter spacing (pt)** and **Text color** independently. **Reset this text style** restores the defaults for the selected element only.

The font list shows families available on the rendering server. For Korean text, choose a family with Hangul support such as Noto Sans CJK KR or Noto Serif CJK KR and check the preview. Use **Margins and spacing** to adjust line spacing and candidate row and column gaps. Use **Line widths (pt)** for rules and writing lines. See [stylesheet settings](stylesheets.md) for the complete list and JSON examples.

In **Style → Typography and alignment → Footer alignment**, set **Page numbers** and **Footer subject** independently. Use **Header and candidate fields** for the exam summary, instructions and candidate field rows, and **Question alignment** for headings and question text.

Set **Written workspace (mm)** under **Style → Margins and spacing** to reserve unruled space for each written response. In **Question bank**, leave **Workspace source** on **Use stylesheet** or choose **Custom height** and enter **Workspace (mm)** for that question or subquestion. Enter zero to remove the extra space.

Under **Style → Visibility**, enable **Unit above question** or **Difficulty above question** to print those values just above each exam prompt. Both switches start off. Questions without a value leave no extra space.

## Selection, preview and download

In **Selection**, choose a range, a random draw or a quota under **Question selection**. **Check selection** shows the resulting question count and score. Under **Exam forms**, choose how many forms to generate and whether to shuffle questions. Choices keep their original numbers on every form. The web editor uses seed 17 when the seed field is empty.

For **By quota**, open **Unit** or **Difficulty** in each quota and check the values to include. The number beside each value counts questions in the current project. A question may match any checked value within one field and must satisfy both fields when both are set. Leave a field unchecked to include all values and questions missing that field.

Under **Quota size**, choose **All matches** to include an entire unit or **Fixed count** to enter the **Question count**. A blank count or `0` also selects all matches. When quotas overlap, each question appears once.

Leave **Target score** blank to accept any total, or enter a number to require that exact score, including zero. In **By quota** mode, the field is in **Selection blueprint**. Choosing **All matches** for any quota turns off the target for the entire draw. Switching every quota back to **Fixed count** restores the value you entered.

At the bottom of **Selection**, enter a **Selection name** under **Saved selections** and choose **Save current settings**. Each entry stores this project's selection and output settings together with its quota blueprint or selected manifest. Choose **Apply** to restore a copy. To update an entry, save again with the same name and confirm. Saving or deleting an entry also saves the current project to your account. Exporting the full project includes the list.

**Preview** shows the printed pages, starting with form A for a batch. Use **−** and **+** to zoom from 50% to 250%, or click the percentage to fit the page. **Generate exam → Generate and download** produces a PDF, a ZIP of PNG pages or a ZIP of the selected documents. Choosing PNG under **File format** reveals **PNG resolution (DPI)**. To reprint a form, open the original bank, select **Replay a manifest** under **Question selection**, then use **Choose manifest** to load that form’s file from the ZIP. The filename appears beside the button.

For a blank paper, use an empty bank with **All questions**. If assembly fails, the preview shows a blank form and the reason. Correct the input to download the exam.

## Import and export

**Import** reads a full project or a single configuration. Choose the file type even if its name lacks a type marker. **Export** uses the exam title and these suffixes.

| File type | Default filename |
| --- | --- |
| Full project | `<title>.project.json` |
| Exam details | `<title>.meta.json` |
| Question bank | `<title>.questions.jsonl` |
| Style | `<title>.style.json` |
| Selection blueprint | `<title>.blueprint.json` |
| Output settings | `<title>.settings.json` |

A full project contains the metadata, questions, stylesheet, blueprint, output settings, saved selections and Base64-encoded images. Importing a standalone blueprint opens quota mode and fills **Target score** from the file. A file without a total leaves the field blank. Exporting a standalone blueprint includes the current target only while it applies. Older projects and saved selections keep their previously chosen target. If both totals were saved without a choice, the value in the output settings takes precedence.

## Projects and style templates

If the registration form shows **Invitation code**, enter the eight-character code from the administrator, including its original capitalization. Returning users sign in with their username and password.

Five incorrect invitation codes from the same IP address pause registration for 60 seconds. Browsers on a shared network can share this limit. The sign-in page stays available during the wait.

Select your username in the sidebar and choose **Change password**. Enter your current password and confirm the new password. Your browser stays signed in and other sessions must sign in again with the new password.

The editor opens the Earth and Moon example when your account has no saved projects. Otherwise, it reopens the last saved project you opened, including on another device. A direct project link opens that project first. For older projects with no opening history, the editor uses the most recently saved one.

Choose **Save** or press Ctrl+S (Command+S on macOS) while editing. Open a saved draft from **My projects**. If two tabs save the same revision, export your current draft before reopening the project.

To reuse a stylesheet, open **Style → My style templates**, enter a name and choose **Save current style**. In another project, select the template and choose **Apply**. Each project gets a copy. Updating or deleting a template affects the account’s template list. [Account storage](deployment.md)
