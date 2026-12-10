# Maintaining the SupplySolver Help Center

The English planner manual is served locally, independently of AI providers. Open **Help** in either interface or use a stable deep link such as `#help?chapter=inventory&section=safety-and-coverage`.

## Content and rendering

- `backend/static/help/content/chapters/`: one structured JSON file per chapter, numbered for reading order.
- `content/manifest.json`: generated chapter metadata, expandable navigation, section anchors and application module links.
- `content/search-index.json`: generated full-section search text; no business or account data.
- `content/coverage.json`: maintained route-to-guide matrix, contextual field hints and source references.
- `feature_coverage.csv`: generated, reviewable coverage matrix.
- `backend/static/help-center.js` and `.css`: shared semantic HTML renderer, search, exercises, contextual drawer and print styling.
- `help/manual.html` and `SupplySolver_Planner_Manual.pdf`: complete local print edition and downloadable PDF.
- `help/samples/`: synthetic canonical JSON inputs, reference supplier lead times, reproducible generator and measured solver evidence.
- `help/assets/`: screenshots captured using an isolated test account and synthetic data.
- `frontend/src/HelpCenter.jsx`, `helpAssets.js`, `frontend/vite.config.js`: optional React adapter and local asset serving/copying. The Python interface needs no frontend build.

The renderer escapes text and attributes. It accepts structured content rather than arbitrary HTML. Image/download URLs must stay inside the local Help asset directory. Never add credentials, operational screenshots, account tokens or private datasets.

## Editing a chapter

Keep existing chapter and section IDs stable: they are public bookmarks and contextual-help targets. Each section uses `id`, `title`, `what`, `why`, `when`, `steps`, `example`, `interpretation`, `decision`, `mistakes` and `related`. This enforces the planner-oriented feature format.

Optional components are:

- `tables: [{caption?, headers: [], rows: [[]]}]`
- `images: [{src: "assets/example.png", alt: "...", caption: "..."}]`
- `prompts: ["..."]` for copyable AI examples
- `calculator: "demand" | "inventory" | "capacity"` for local, illustrative arithmetic
- `quiz: {question, options: [], answer: 0, explanation}`; answer is a zero-based index
- `faqs: [{question, answer, level}]`
- `terms: [{term, definition, relevance, example}]`
- `related: [{chapter, section?, label}]`

Use professional English and distinguish implemented behavior, partial support, reference-only data and unavailable functionality. Every example number must be labeled illustrative or linked to an actual reproducible execution. Do not promise order OTIF, weekly inventory trajectories, supplier receipt scheduling, food-safety certification or executable decision modes that the model does not provide.

Change the documentation version/date in `backend/tools/build_help.py` when publishing a revised manual. Application version currently follows the backend's `0.2` release and the Planning Studio capability set.

## Rebuilding and checking

From the repository root:

```powershell
python backend/tools/build_help.py
python backend/tools/build_help.py --check
python -m pytest backend/test_help_center.py backend/test_help_training_case.py -q
```

The build tool uses Python's standard library. It regenerates navigation, search, coverage CSV and a content hash. Tests check all routes against the actual shared registry, all chapter/section links, source field/capability references, screenshots, FAQ count, generated metadata and PDF freshness. Optional JavaScript helper tests use Node if available (`SOLVER_NODE` may specify its executable); Node is never required to run the Python application.

For browser verification and PDF regeneration, use a separate QA environment with Playwright and an installed Edge/Chromium browser. See `python backend/smoke_help_browser.py --help`. The smoke script creates a temporary user registry, scenario workspace and plans database. It must not point at operational storage.

The complete print HTML uses the same content and escapes as the in-app reader. PDF generation must wait for `#manual[data-ready=true]`, loaded screenshots and fonts, then print A4 with backgrounds and page numbers. After a successful PDF generation, copy the current `content/content-sha256.txt` to `content/pdf-content-sha256.txt`. A chapter change requires regenerating the PDF; tests detect a stale print edition.

For the optional React interface, run the established Vite production build after regenerating content. Its local plugin copies the complete first-party Help directory, renderer and CSS into the output and supports configured base paths such as `/Solver/`. It does not add a runtime package.

## Training and contextual help safety

Reading, search, calculators, quizzes and copying prompts never change planning data. The case study's **Create isolated training baseline** and **Create isolated training alternative** controls requires an explicit checkbox and button click, then invokes the existing owner-authorized scenario API. It creates a new scenario without changing the active planning context or executing a solve. Select that scenario separately in Active Scenarios when ready.

A contextual question-mark opens a local guide over the current workspace. Closing the drawer restores focus and leaves the underlying form mounted. Opening the full Help workspace uses the app's parked workspace architecture. Keep these draft-preservation behaviors covered by browser checks when changing navigation.

Training results are produced by `optimize()` using the existing mathematical model. Supplier lead-time CSV values are reference data; they do not activate purchase receipt timing in the solver. Regenerate evidence and update case-study text together after any model change.

## Coverage and accessibility

The route coverage matrix includes every canonical shared workspace, including Planning Studio and Help. Field hints are maintained for key business inputs and KPIs; add a source reference and valid guide link for each new hint.

Target WCAG 2.1 AA: semantic landmarks, visible labels/focus, keyboard navigation, focus restoration/trapping for contextual dialogs, high-contrast light/dark styling, responsive tables and reduced-motion support. Automated browser checks cover the exercised flows and sizes; they are not a formal accessibility certification. Arrange screen-reader and planner acceptance testing before a production rollout.
