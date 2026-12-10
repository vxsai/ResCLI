# ResCLI
#### Description:

ResCLI is a lightweight, terminal-based academic research paper reader for arXiv built in Python using the Textual TUI framework. It allows users to browse the latest preprints by category, run keyword or arXiv-ID searches, read formatted abstracts and full papers directly inside the terminal, manage local bookmarks, download PDFs, and open papers in an external browser—all without leaving the keyboard.

### Features

* **Live arXiv Feed & Search:** Launches into the latest `cs.AI` submissions sorted by submission date. Users can search by plain keywords (sorted by relevance), direct arXiv IDs (e.g., `2305.12345` or `2305.12345v1`), or arXiv query prefixes (`cat:`, `ti:`, `au:`, `abs:`, and `all:`).
* **Pagination:** Browse through feed and search results page by page without reloading the application.
* **Dedicated Reader Screen:** Selecting any paper opens a scrollable Markdown reader displaying the formatted title, arXiv ID, publication date, authors, category tags, abstract, and PDF URL.
* **Full Paper Reading:** Fetch and read the complete paper in the terminal. ResCLI first requests the arXiv HTML version, strips navigation and boilerplate elements, preserves MathML equations as LaTeX expressions (`$...$` and `$$...$$`), and converts the document to clean Markdown. If an HTML version is unavailable, it automatically falls back to extracting text directly from the paper's PDF.
* **Local Bookmarks:** Save or remove favorite papers in a persistent JSON file (`~/.rescli_bookmarks.json`) and switch between the live feed and saved bookmarks at any time.
* **PDF Downloads & Browser Handoff:** Download papers locally as `.pdf` files or launch the paper's URL in the system browser, with built-in support for both standard desktop environments and Android via Termux.

### Controls

**Feed View (`ResCLIApp`)**
* `Enter` — Open the selected paper in the reader
* `/` — Focus the search bar (use `cat:<category>` such as `cat:cs.GR` to switch categories)
* `n` / `p` — Load the next or previous page of results
* `b` — Toggle between the live arXiv feed and saved bookmarks
* `r` — Refresh the current feed
* `q` — Quit the application

**Reader View (`ReaderScreen`)**
* `f` — Fetch and display the full paper text
* `s` — Toggle bookmark (save/remove)
* `d` — Download the paper as a PDF
* `o` — Open the paper's PDF URL in the browser
* `b` — Return to the paper list

### Installation & Usage

Install the third-party dependencies listed in `requirements.txt`, then launch the TUI:

```bash
pip install -r requirements.txt
python project.py
```

To run the unit test suite:

```bash
pytest test_project.py
```

### Project Structure

* **`project.py`:** Contains both the standalone backend logic and the Textual user interface. Top-level functions handle URL construction (`build_url`), Atom XML parsing (`parse_feed`), metadata formatting (`format_paper`), HTML-to-Markdown conversion with LaTeX preservation (`html_paper_to_markdown`), PDF text extraction (`extract_pdf_text`), bookmark persistence (`load_bookmarks`, `save_bookmarks`, `toggle_bookmark`), network requests (`fetch_feed`, `fetch_full_paper`, `download_pdf`), and browser launching (`open_browser`). Two Textual classes, `ResCLIApp` and `ReaderScreen`, wire these functions into an interactive multi-screen TUI launched from `main()`.
* **`test_project.py`:** Contains `pytest` unit tests verifying the core top-level helper functions in `project.py` independently of the terminal UI.
* **`requirements.txt`:** Lists the external Python packages required by the project (`requests`, `feedparser`, `html2text`, `beautifulsoup4`, `pypdf`, and `textual`).

### Design Choices

* **Separation of Backend Logic and UI:** Rather than embedding API calls, XML/HTML parsing, and file I/O inside Textual widget methods, all core logic lives in standalone top-level functions. This keeps `project.py` modular, satisfies CS50P's testing structure, and allows `test_project.py` to test business logic without mocking the entire TUI event loop.
* **Non-Blocking Network Operations:** arXiv API queries, full-paper downloads, and PDF fetches can take several seconds. Wrapping these blocking `requests` calls inside Textual's `@work(exclusive=True)` workers using `asyncio.to_thread()` prevents the terminal interface from freezing and prevents overlapping requests when a user triggers actions rapidly.
* **HTML-First Full Paper Pipeline:** PDF text extraction often loses headings, paragraph boundaries, and mathematical notation. Prioritizing arXiv's experimental HTML endpoint (`arxiv.org/html/<id>`) with `BeautifulSoup` and `html2text` produces much cleaner readable Markdown while preserving inline and block LaTeX equations, with `pypdf` serving as a reliable fallback for older papers without HTML builds.
* **Cross-Platform Desktop and Termux Compatibility:** Because ResCLI was developed and tested on Android using Termux in addition to targeting desktop terminals, `download_pdf()` checks for Termux's shared `~/storage/downloads` directory before defaulting to `~/Downloads`, and `open_browser()` detects `termux-open-url` before falling back to Python's standard `webbrowser` module.
