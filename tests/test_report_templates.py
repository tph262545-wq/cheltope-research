"""Template structure, disclaimer, and API checks that do not call external APIs."""

import asyncio
import base64
import os
import re
import unittest
import zlib

os.environ.setdefault("TAVILY_API_KEY", "test-key")
os.environ.setdefault("OPENROUTER_API_KEY", "test-key")

from langchain_core.prompts import ChatPromptTemplate

from backend.nodes.grounding import GroundingNode
from backend.nodes.researchers.base import BaseResearcher
from backend.prompts import (
    COMPANY_ANALYZER_QUERY_PROMPT,
    COMPANY_BRIEFING_PROMPT,
    COMPILE_CONTENT_PROMPT,
    CONTENT_SWEEP_PROMPT,
    FINANCIAL_ANALYZER_QUERY_PROMPT,
)
from backend.report_format import (
    append_disclaimer,
    render_structured_report,
    report_has_required_sections,
)
from backend.services.pdf_service import PDFService
from backend.templates import (
    UnknownReportTemplate,
    get_template,
    normalize_template_id,
    public_templates,
)


def _pdf_streams(raw: bytes) -> list[bytes]:
    """Inflate Flate and ASCII85+Flate streams so tests can read the page text."""
    decoded = []
    for match in re.finditer(rb"/Filter\s*\[([^\]]+)\]\s*/Length\s+\d+\s*>>\s*stream\n", raw):
        filters = match.group(1)
        start = match.end()
        end = raw.find(b"endstream", start)
        chunk = raw[start:end].strip()
        try:
            if b"ASCII85Decode" in filters:
                payload = chunk[:-2] if chunk.endswith(b"~>") else chunk
                chunk = base64.a85decode(payload, adobe=False)
            if b"FlateDecode" in filters:
                chunk = zlib.decompress(chunk)
        except Exception:
            continue
        decoded.append(chunk)
    return decoded


def pdf_contains(raw: bytes, text: str) -> bool:
    haystacks = [raw, *_pdf_streams(raw)]
    needle = text.encode("utf-8")
    return any(needle in blob or needle.lower() in blob.lower() for blob in haystacks)


class ReportTemplateTests(unittest.TestCase):
    def test_template_catalog(self):
        ids = [item["id"] for item in public_templates()]
        self.assertEqual(ids, ["company", "earnings", "macro", "crypto"])
        self.assertEqual(normalize_template_id(None), "company")
        self.assertEqual(normalize_template_id("  Crypto "), "crypto")
        with self.assertRaises(UnknownReportTemplate):
            normalize_template_id("portfolio")

    def test_company_template_keeps_original_prompts(self):
        company = get_template("company")
        self.assertTrue(company.use_legacy_prompts)
        self.assertEqual(company.compile_prompt(), COMPILE_CONTENT_PROMPT)
        self.assertEqual(company.sweep_prompt(), CONTENT_SWEEP_PROMPT)
        self.assertEqual(company.section("company").query_prompt, COMPANY_ANALYZER_QUERY_PROMPT)
        self.assertEqual(company.section("company").briefing_prompt, COMPANY_BRIEFING_PROMPT)
        self.assertEqual(company.section("financial").query_prompt, FINANCIAL_ANALYZER_QUERY_PROMPT)
        self.assertEqual(company.section("financial").search_topic, "finance")
        self.assertEqual(company.section("news").search_topic, "news")

    def test_other_templates_change_queries_and_sections(self):
        company_financial = get_template("company").section("financial").query_prompt
        earnings = get_template("earnings")
        macro = get_template("macro")
        crypto = get_template("crypto")

        self.assertNotEqual(earnings.section("financial").query_prompt, company_financial)
        self.assertIn("earnings", earnings.section("financial").query_prompt.lower())
        self.assertEqual(
            [section.title for section in earnings.sections],
            [
                "Business and Filing Context",
                "Earnings and Results",
                "Peer and Sector Context",
                "Filings and Developments",
            ],
        )
        self.assertIn("sector", macro.section("company").query_prompt.lower())
        self.assertIn("macro", macro.section("financial").briefing_prompt.lower())
        self.assertEqual(macro.section("financial").search_topic, "general")

        crypto_blob = " ".join(
            section.query_prompt + section.briefing_prompt + section.title
            for section in crypto.sections
        ).lower()
        self.assertIn("tokenomics", crypto_blob)
        self.assertIn("team", crypto_blob)
        self.assertIn("on-chain", crypto_blob)
        self.assertIn("risk", crypto_blob)
        self.assertEqual(crypto.section("financial").title, "Tokenomics")
        self.assertEqual(crypto.section("news").title, "Market Data, Sources, and Risks")

    def test_prompts_format_without_leftover_placeholders(self):
        for template in (get_template(item["id"]) for item in public_templates()):
            for section in template.sections:
                rendered = section.briefing_prompt.format(
                    company="Example",
                    industry="Software",
                    hq_location="Remote",
                )
                self.assertNotIn("{company}", rendered)
                self.assertNotIn("{industry}", rendered)
                self.assertNotIn("{hq_location}", rendered)
            guidelines = template.query_guidelines.format(company="Example")
            self.assertNotIn("{company}", guidelines)
            ChatPromptTemplate.from_messages([
                ("system", template.query_system),
                ("user", template.compile_prompt()),
            ])
            ChatPromptTemplate.from_messages([
                ("system", template.sweep_system_message()),
                ("user", template.sweep_prompt()),
            ])

    def test_structured_reports_include_sections_and_disclaimer(self):
        briefings = {
            "company": "* Company fact",
            "industry": "* Industry fact",
            "financial": "* Financial fact",
            "news": "* News fact",
        }
        for template_id in ("company", "earnings", "macro", "crypto"):
            template = get_template(template_id)
            report = render_structured_report("Ada", template, briefings, "## References\n\n* Source")
            self.assertTrue(report.startswith("# Ada "))
            self.assertIn(template.title_suffix, report.splitlines()[0])
            self.assertTrue(report_has_required_sections(report, template))
            for section in template.sections:
                self.assertIn(f"## {section.title}", report)
            self.assertIn("## References", report)
            self.assertIn("Not investment advice", report)
            self.assertIn("Không phải lời khuyên đầu tư", report)
            self.assertEqual(append_disclaimer(report), report if report.endswith("\n") else report + "\n")

    def test_disclaimer_is_appended_once(self):
        once = append_disclaimer("# Ada Research Report\n\n## Company Overview\n\n* Fact")
        twice = append_disclaimer(once)
        self.assertEqual(once, twice)
        self.assertEqual(twice.count("## Disclaimer"), 1)

    def test_search_topic_override(self):
        researcher = BaseResearcher.__new__(BaseResearcher)
        researcher.analyst_type = "financial_analyzer"
        researcher._search_topic = "general"
        self.assertNotIn("topic", researcher._get_search_params())
        researcher._search_topic = "finance"
        self.assertEqual(researcher._get_search_params()["topic"], "finance")
        researcher.analyst_type = "news_analyzer"
        researcher._search_topic = "news"
        self.assertEqual(researcher._get_search_params()["topic"], "news")

    def test_pdf_includes_disclaimer(self):
        service = PDFService({"pdf_output_dir": "pdfs"})
        ok, result = service.generate_pdf_stream("# Ada Research Report\n\n## Company Overview\n\n* Fact", "Ada")
        self.assertTrue(ok)
        buffer, _filename = result
        raw = buffer.getvalue()
        self.assertTrue(raw.startswith(b"%PDF"))
        self.assertTrue(pdf_contains(raw, "Not investment advice"))
        self.assertTrue(pdf_contains(raw, "Disclaimer"))
        # Subset font map includes U+1EDD (ờ in "lời") only because the Vietnamese line was drawn.
        self.assertTrue(pdf_contains(raw, "1EDD"))

    def test_grounding_keeps_template(self):
        result = asyncio.run(GroundingNode().run({
            "company": "Ada",
            "report_template": "crypto",
            "job_id": "job-test-crypto",
        }))
        self.assertEqual(result["report_template"], "crypto")
        self.assertIn("crypto due diligence", result["messages"][0].content.lower())


class ApiTemplateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        from application import app

        cls.client = TestClient(app)

    def test_templates_endpoint(self):
        response = self.client.get("/templates")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(
            [item["id"] for item in payload["templates"]],
            ["company", "earnings", "macro", "crypto"],
        )
        crypto = next(item for item in payload["templates"] if item["id"] == "crypto")
        titles = [section["title"] for section in crypto["sections"]]
        self.assertIn("Tokenomics", titles)
        self.assertIn("Market Data, Sources, and Risks", titles)

    def test_unknown_template_is_rejected(self):
        response = self.client.post("/research", json={"company": "Ada", "report_template": "nope"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("Unknown report template", response.json()["detail"])

    def test_health(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["product"], "Cheltope Company Research")


if __name__ == "__main__":
    unittest.main()
