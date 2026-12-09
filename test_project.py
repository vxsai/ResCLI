
import project
import pytest

def test_build_url():
    # Default feed
    default_url = project.build_url()
    assert "search_query=cat%3Acs.AI" in default_url
    assert "sortBy=submittedDate" in default_url
    assert "sortOrder=descending" in default_url

    # Direct arXiv ID lookup (plain and versioned with extra spaces)
    id_url = project.build_url("1706.03762")
    assert "id_list=1706.03762" in id_url
    assert "sortBy" not in id_url

    versioned_url = project.build_url("  2401.12345v2  ")
    assert "id_list=2401.12345v2" in versioned_url
    assert "sortBy" not in versioned_url

    # Plain keyword search
    keyword_url = project.build_url("voxel engine")
    assert "search_query=all%3Avoxel+engine" in keyword_url
    assert "sortBy=relevance" in keyword_url

    # Prefixed search (keeps existing prefix without prepending all:)
    author_url = project.build_url("au:hinton")
    assert "search_query=au%3Ahinton" in author_url
    assert "all%3A" not in author_url
    assert "sortBy=relevance" in author_url



 
SAMPLE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>http://arxiv.org/abs/1706.03762v7</id>
    <published>2017-06-12T17:57:34Z</published>
    <title>Attention Is All
      You Need</title>
    <summary>  The dominant sequence
      transduction models are based on neural networks.  </summary>
    <author><name>Ashish Vaswani</name></author>
    <author><name>Noam Shazeer</name></author>
    <link href="http://arxiv.org/abs/1706.03762v7" rel="alternate" type="text/html"/>
    <link title="pdf" href="http://arxiv.org/pdf/1706.03762v7" rel="related" type="application/pdf"/>
    <category term="cs.CL" scheme="http://arxiv.org/schemas/atom"/>
    <category term="cs.LG" scheme="http://arxiv.org/schemas/atom"/>
  </entry>
</feed>
"""

def test_parse_feed():
    papers = project.parse_feed(SAMPLE_XML)
    assert len(papers) == 1

    paper = papers[0]
    assert paper["id"] == "1706.03762v7"
    assert paper["title"] == "Attention Is All You Need"
    assert paper["summary"] == "The dominant sequence transduction models are based on neural networks."
    assert paper["published"] == "2017-06-12"
    assert paper["authors"] == ["Ashish Vaswani", "Noam Shazeer"]
    assert paper["categories"] == ["cs.CL", "cs.LG"]
    assert paper["pdf_url"] == "http://arxiv.org/pdf/1706.03762v7"

    # Empty feed returns empty list
    assert project.parse_feed('<feed xmlns="http://www.w3.org/2005/Atom"></feed>') == []



def test_format_paper():
    paper = {
        "id": "1706.03762v7",
        "title": "Attention Is All You Need",
        "summary": "A" * 250,
        "published": "2017-06-12",
        "authors": ["Author 1", "Author 2", "Author 3", "Author 4"],
        "categories": ["cs.CL", "cs.LG"],
        "pdf_url": "http://arxiv.org/pdf/1706.03762v7",
    }

    output = project.format_paper(paper, index=1, max_summary=20)
    assert "[1] Attention Is All You Need" in output
    assert "ID: 1706.03762v7 | Date: 2017-06-12" in output
    assert "Authors: Author 1, Author 2, Author 3 et al." in output
    assert "Tags: cs.CL, cs.LG" in output
    assert f"Summary: {'A' * 20}..." in output
    assert "PDF: http://arxiv.org/pdf/1706.03762v7" in output

    # Empty fields fall back cleanly
    minimal = project.format_paper({"title": "Untitled"})
    assert minimal.startswith("Untitled\n")
    assert "Authors: Unknown" in minimal
    assert "Tags: N/A" in minimal
    assert "PDF: N/A" in minimal



SAMPLE_HTML = """
<html>
  <body>
    <header>arXiv Header</header>
    <nav>Navigation Links</nav>
    <article>
      <h1>Voxel Simulation</h1>
      <script>console.log("ignore me");</script>
      <p>Energy obeys <math alttext=" E = mc^2 "><mi>E</mi></math>.</p>
      <math display="block">
        <semantics>
          <annotation encoding="application/x-tex">a^2 + b^2 = c^2</annotation>
        </semantics>
      </math>
      <math></math>
      <img src="diagram.png" alt="Diagram" />
      <footer>Paper Footer</footer>
    </article>
  </body>
</html>
"""


def test_html_paper_to_markdown():
    md = project.html_paper_to_markdown(SAMPLE_HTML)

    assert "# Voxel Simulation" in md
    assert "$E = mc^2$" in md
    assert "$$a^2 + b^2 = c^2$$" in md

    # Boilerplate, scripts, images, and empty math tags are stripped
    assert "arXiv Header" not in md
    assert "Navigation Links" not in md
    assert "ignore me" not in md
    assert "Paper Footer" not in md
    assert "diagram.png" not in md



def make_sample_pdf(text):
    stream = f"BT /F1 12 Tf 10 100 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref_pos = len(pdf)
    pdf += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        pdf += f"{off:010d} 00000 n \n".encode()
    pdf += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF".encode()
    return bytes(pdf)


def test_extract_pdf_text():
    assert project.extract_pdf_text(b"") == ""

    pdf_bytes = make_sample_pdf("Voxel Physics Engine")
    text = project.extract_pdf_text(pdf_bytes)
    assert "Voxel Physics Engine" in text

