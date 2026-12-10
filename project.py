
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

BASE_URL = "https://export.arxiv.org/api/query"
BOOKMARKS_FILE = Path.home() / ".rescli_bookmarks.json"
HEADERS = {"User-agent": "ResCLI/1.0(arXiv Reader)"}

def main():
	print(build_url("au:hinton"))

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

def download_pdf(paper,folder=Path.home()/"Downloads"):
	paper_id = paper.get("id", "").strip()
	if not paper_id:
		raise ValueError("Paper ID missing")

	pdf_url = paper.get("pdf_url") or f"https://arxiv.org/pdf/{paper_id}"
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
		


if __name__ == "__main__":
	main()
