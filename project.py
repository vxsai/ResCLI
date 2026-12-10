
import re
import json
import urllib.parse
import requests
import shutil
import subprocess
import webbrowser

import feedparser
import html2text
from bs4 import BeautifulSoup
from io import BytesIO
from pypdf import PdfReader
from pathlib import Path

import asyncio
from textual import work
from textual.app import App, ComposeResult
from textual.widgets import Footer, Header, Input, Label, ListItem, ListView, Static, Markdown
from textual.screen import Screen
from textual.containers import VerticalScroll

BASE_URL = "https://export.arxiv.org/api/query"
BOOKMARKS_FILE = Path.home() / ".rescli_bookmarks.json"
HEADERS = {"User-agent": "ResCLI/1.0(arXiv Reader)"}

def main():
	ResCLIApp().run()

def build_url(query="", category="cs.AI", start=0, max_results=10, sort_by=None):
	query = query.strip()
	params = {}
	if query == "":
		params["search_query"]= f"cat:{category}"
		if sort_by== None:
			sort_by = "submittedDate"
	elif re.fullmatch(r"^\d{4}\.[0-9]{4,5}(v[0-9]+)?$", query):
		params["id_list"]= query
	else:
		if query.startswith(("all:", "ti:", "au:", "abs:", "cat:")):
			params["search_query"]= query
		else:
			params["search_query"]= "all:"+query
		if sort_by== None:
			sort_by= "relevance"

	params["start"] = start
	params["max_results"] = max_results
	if "search_query" in params:
		params["sortBy"] = sort_by
		params["sortOrder"] = "descending"
	query_string = urllib.parse.urlencode(params)
	
	return BASE_URL + "?" + query_string

def parse_feed(xml_text):
	feed = feedparser.parse(xml_text)
	papers = []
	for entry in feed.entries:
		entry_id = entry.get("id","").split("/abs/")[-1]
		entry_title = " ".join(entry.get("title","").split())
		entry_summary = " ".join(entry.get("summary", "").split())
		entry_published = entry.get("published","")[:10]

		aut = entry.get("authors", [])
		author = [author.get("name", "") for author in aut]

		tags = entry.get("tags", [])
		tag = [tag.get("term", "") for tag in tags]

		links = entry.get("links", [])
		pdf_url = ""
		for link in links:
			if link.get("title") == "pdf" or link.get("type") == "application/pdf":
				pdf_url = link.get("href", "")
				break

		papers.append({"id": entry_id,
				"title": entry_title,
				"summary": entry_summary, 
				"published": entry_published,
				"authors": author,
				"categories": tag,
				"pdf_url": pdf_url })

	return papers
	

def format_paper(paper, index=None, max_summary=200):
	title = paper.get("title", "")
	if index is not None:
		title = f"[{index}] " + title

	authors = paper.get("authors", [])
	if not authors:
		authors_str = "Unknown"
	elif len(authors)> 3:
		authors_str = ", ".join(authors[:3]) + " et al."
	else:
		authors_str = ", ".join(authors)

	categories = paper.get("categories", [])
	if not categories:
		cats_str = "N/A"
	else:
		cats_str = ", ".join(categories)

	summary = paper.get("summary", "")
	if len(summary) > max_summary:
		summary = summary[:max_summary].rstrip() + "..." 

	paper_id = paper.get("id") or "N/A"
	published = paper.get("published") or "N/A"
	pdf_url = paper.get("pdf_url") or "N/A"

	lines = [
		title,
		f"ID: {paper_id} | Date: {published}",
		f"Authors: {authors_str}",
		f"Tags: {cats_str}",
		f"Summary: {summary}",
		f"PDF: {pdf_url}",
	]
	return "\n".join(lines)


def html_paper_to_markdown(html_text):
	soup = BeautifulSoup(html_text,"html.parser")
	content = soup.find("article") or soup.body or soup
	for cont in content.find_all(["nav", "header", "footer", "script", "style"]):
		cont.decompose()

	for math_tag in content.find_all("math"):
		latex = math_tag.get("alttext", "")
		if not latex:
			ann = math_tag.find("annotation", attrs={"encoding":"application/x-tex"})
			if ann:
				latex = ann.get_text()
		latex = latex.strip()
		if not latex:
			math_tag.decompose()
			continue
		if math_tag.get("display") == "block":
			math_tag.replace_with(f"\n\n$${latex}$$\n\n")
		else:
			math_tag.replace_with(f"${latex}$")

	converter = html2text.HTML2Text()
	converter.body_width = 0
	converter.ignore_images = True

	markdown = converter.handle(str(content))
	return re.sub(r"\n{3,}","\n\n", markdown).strip()

def extract_pdf_text(pdf_bytes):
	if not pdf_bytes:
		return ""

	reader = PdfReader(BytesIO(pdf_bytes))
	pages_text = []
	for page in reader.pages:
		text = (page.extract_text() or "").strip()
		if text != "":
			pages_text.append(text)

	full_text = "\n\n".join(pages_text)
	return re.sub(r"\n{3,}", "\n\n", full_text).strip()

def load_bookmarks(filepath=BOOKMARKS_FILE):
	path = Path(filepath)
	if not path.exists():
		return []
	try:
		with open(path, "r", encoding="utf-8") as file:
			data = json.load(file)
			if isinstance(data, list):
				return data
			else:
				return []
	except (json.JSONDecodeError, OSError):
		return []

def save_bookmarks(bookmarks,filepath=BOOKMARKS_FILE):
	path = Path(filepath)
	with open(path, "w", encoding="utf-8") as file:
		json.dump(bookmarks,file, indent=2, ensure_ascii=False)

def toggle_bookmark(paper,filepath=BOOKMARKS_FILE):
	bookmarks = load_bookmarks(filepath)
	paper_id = paper.get("id")
	if not paper_id:
		return False

	if any(b.get("id") == paper_id for b in bookmarks):
		bookmarks = [b for b in bookmarks if b.get("id") != paper_id]
		save_bookmarks(bookmarks, filepath)
		return False
	else:
		bookmarks.append(paper)
		save_bookmarks(bookmarks, filepath)
		return True


def fetch_feed(query="", category="cs.AI", start=0, max_results=15, sort_by=None):
	url = build_url(query=query, category=category, start=start, max_results=max_results, sort_by=sort_by)
	response = requests.get(url,headers=HEADERS, timeout=15)
	response.raise_for_status()
	return parse_feed(response.text)

def fetch_full_paper(paper):
	paper_id = paper.get("id", "").strip()
	if not paper_id:
		return ""
	html_resp = requests.get(f"https://arxiv.org/html/{paper_id}",headers=HEADERS, timeout=15)
	if html_resp.status_code == 200 and "text/html" in html_resp.headers.get("Content-Type", ""):
		return html_paper_to_markdown(html_resp.text)

	pdf_url = paper.get("pdf_url") or f"https://arxiv.org/pdf/{paper_id}"
	pdf_resp = requests.get(pdf_url, headers=HEADERS, timeout=20)
	pdf_resp.raise_for_status()
	return extract_pdf_text(pdf_resp.content)

def download_pdf(paper,folder=None):
	paper_id = paper.get("id", "").strip()
	if not paper_id:
		raise ValueError("Paper ID missing")

	pdf_url = paper.get("pdf_url") or f"https://arxiv.org/pdf/{paper_id}"
	if folder is None:
		termux_dl = Path.home()/"storage"/ "downloads"
		out_dir = termux_dl if termux_dl.exists() else Path.home()/"Downloads"
	else:
		out_dir = Path(folder)
	out_dir.mkdir(parents=True, exist_ok=True)
	safe_name = paper_id.replace("/", "_") + ".pdf"
	dest = out_dir/safe_name

	resp = requests.get(pdf_url, headers=HEADERS, timeout=25)
	resp.raise_for_status()
	dest.write_bytes(resp.content)
	return str(dest)


def open_browser(url):
	if not url:
		return False
	if shutil.which("termux-open-url"):
		subprocess.run(["termux-open-url", url], check=False)
		return True
	else:
		return webbrowser.open(url)
		

class ResCLIApp(App):
    TITLE = "ResCLI"
    SUB_TITLE = "arXiv Terminal Reader"

    CSS = """
    #status {
        padding: 0 1;
        color: $text-muted;
    }
    ListView {
        height: 1fr;
    }
    """

    BINDINGS = [
        ("q", "quit", "Quit"),
        ("/", "focus_search", "Search"),
        ("r", "refresh_feed", "Refresh"),
        ("n", "next_page", "Next"),
        ("p", "prev_page", "Prev"),
        ("b", "toggle_bookmarks", "Bookmarks")
    ]

    def __init__(self):
        super().__init__()
        self.papers = []
        self.query = ""
        self.category = "cs.AI"
        self.start = 0
        self.viewing_bookmarks = False

    def compose(self) -> ComposeResult:
        yield Header()
        yield Input(placeholder="Search arXiv (or cat:cs.GR)...", id="search")
        yield Static("Loading papers...", id="status")
        yield ListView(id="paper-list")
        yield Footer()

    def on_mount(self) -> None:
        self.load_papers()

    def set_status(self, message: str) -> None:
        self.query_one("#status", Static).update(message)

    def action_focus_search(self) -> None:
        self.query_one("#search", Input).focus()

    def action_refresh_feed(self) -> None:
        self.viewing_bookmarks = False
        self.load_papers()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        text = event.value.strip()
        if text.lower().startswith("cat:"):
            self.category = text[4:].strip() or "cs.AI"
            self.query = ""
        else:
            self.query = text
        self.start = 0
        self.query_one("#paper-list", ListView).focus()
        self.viewing_bookmarks = False
        self.load_papers()

    @work(exclusive=True)
    async def load_papers(self) -> None:
        self.set_status("Fetching from arXiv...")
        try:
            papers = await asyncio.to_thread(
                fetch_feed,
                query= self.query,
                category=self.category,
                start=self.start,
            )
            await self.update_paper_list(papers)
        except Exception as e:
            self.set_status(f"Error: {e}")

    async def update_paper_list(self, papers: list) -> None:
        self.papers = papers
        lv = self.query_one("#paper-list", ListView)
        await lv.clear()
        if not papers:
            self.set_status("No papers found.")
            return
        for p in papers:
            title = p.get("title") or "Untitled"
            pub = (p.get("published") or "")[:10]
            await lv.append(ListItem(Label(f"[{pub}] {title}", markup=False)))
        label= f"Query: {self.query}" if self.query else f"Category: {self.category}"
        self.set_status(f"{label} | {len(papers)} papers")

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        if event.index is not None and 0 <= event.index < len(self.papers):
            chosen_paper = self.papers[event.index]
            self.push_screen(ReaderScreen(chosen_paper))

    def action_next_page(self) -> None:
        if self.viewing_bookmarks:
            return
        self.start += getattr(self, "max_results", 20)
        self.load_papers()

    def action_prev_page(self) -> None:
        if self.viewing_bookmarks:
            return
        step = getattr(self, "max_results", 20)
        if self.start == 0:
            self.set_status("Already on first page")
            return
        self.start = max(0, self.start - step)
        self.load_papers()

    async def action_toggle_bookmarks(self) -> None:
        if self.viewing_bookmarks:
            self.viewing_bookmarks = False
            self.load_papers()
            return

        self.viewing_bookmarks = True
        saved = load_bookmarks()
        if isinstance(saved, dict):
            saved = list(saved.values())
        await self.update_paper_list(saved)
        self.set_status(
            f"Bookmarks | {len(saved)} saved" if saved else "No bookmarks saved yet"
        )


class ReaderScreen(Screen):
	BINDINGS = [
		("b", "go_back", "Back"),
		("o", "open_browser", "Open Browser"),
		("s", "toggle_bookmark", "Bookmark"),
		("f", "load_full", "Full Paper"),
		("d", "download_pdf", "Download Paper")
	]

	def __init__(self,paper):
		super().__init__()
		self.p = paper
	
	def compose(self) -> ComposeResult:
		yield Header()
		yield Static("Loading...", id="Status")
		with VerticalScroll():
			yield Markdown("", id="Content")
		yield Footer()

	def on_mount(self) -> None:
		content = format_paper(self.p)
		self.query_one("#Content", Markdown).update(content)
		self.query_one("#Status", Static).update("Abstract loaded")

	def action_go_back(self) -> None:
		self.dismiss()

	def set_status(self, message: str) -> None:
		self.query_one("#Status", Static).update(message)

	def action_toggle_bookmark(self) -> None:
		try:
			saved = toggle_bookmark(self.p)
			if saved:
				self.set_status("Saved")
			else:
				self.set_status("Removed")
		except Exception as e:
			self.set_status(f"Error: {e}")

	def action_open_browser(self) -> None:
		try:
			url = self.p.get("pdf_url")
			if url:
				open= open_browser(url)
				if open:
					self.set_status("Opening...")
				else:
					self.set_status("Failed to Open")
			else:
				self.set_status("No URL Found")
		except Exception as e:
			self.set_status(f"Error: {e}")

	@work(exclusive=True)
	async def action_load_full(self) -> None:
		self.set_status("Fetching from arXiv...")
		try:
			paper = await asyncio.to_thread(fetch_full_paper, self.p)
			if paper:
				await self.query_one("#Content", Markdown).update(paper)
				self.set_status("Full Paper loaded")
			else:
				self.set_status("Full Paper unavailable")
		except Exception as e:
			self.set_status(f"Error: {e}")

	@work(exclusive=True)
	async def action_download_pdf(self) -> None:
		self.set_status("Downloading PDF...")
		try:
			path = await asyncio.to_thread(download_pdf, self.p)
			self.set_status(f"Saved {path}")
		except Exception as e:
			self.set_status(f"Error: {e}")

if __name__ == "__main__":
	main()
