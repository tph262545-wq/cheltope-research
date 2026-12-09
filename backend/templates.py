"""Selectable report templates for the research pipeline.

The LangGraph shape stays the same for every template: four parallel analysts
(company, financial, industry, news) search, then briefing and editing run.
A template only changes the search prompts, briefing prompts, and the section
outline the editor must follow. ``company`` keeps the original prompts.
"""

from dataclasses import dataclass

from .prompts import (
    COMPANY_ANALYZER_QUERY_PROMPT,
    COMPANY_BRIEFING_PROMPT,
    COMPILE_CONTENT_PROMPT,
    CONTENT_SWEEP_PROMPT,
    CONTENT_SWEEP_SYSTEM_MESSAGE,
    EDITOR_SYSTEM_MESSAGE,
    FINANCIAL_ANALYZER_QUERY_PROMPT,
    FINANCIAL_BRIEFING_PROMPT,
    INDUSTRY_ANALYZER_QUERY_PROMPT,
    INDUSTRY_BRIEFING_PROMPT,
    NEWS_BRIEFING_PROMPT,
    NEWS_SCANNER_QUERY_PROMPT,
    QUERY_FORMAT_GUIDELINES,
)

DEFAULT_TEMPLATE_ID = "company"

_ANALYST_KEYS = {
    "company_analyzer": "company",
    "financial_analyzer": "financial",
    "industry_analyzer": "industry",
    "news_analyzer": "news",
}


class UnknownReportTemplate(ValueError):
    """Raised when a client asks for a template id this build does not have."""


@dataclass(frozen=True)
class ReportSection:
    """One research bucket and the heading it becomes in the report."""

    key: str
    title: str
    label: str
    query_prompt: str
    briefing_prompt: str
    # "general" disables Tavily's topic filter. "finance" and "news" set it.
    search_topic: str = "general"


@dataclass(frozen=True)
class ReportTemplate:
    id: str
    label: str
    description: str
    title_suffix: str
    hero: str
    subject_label: str
    subject_placeholder: str
    url_label: str
    url_placeholder: str
    location_label: str
    location_placeholder: str
    industry_label: str
    industry_placeholder: str
    query_system: str
    query_guidelines: str
    sections: tuple[ReportSection, ...]
    use_legacy_prompts: bool = False

    def section(self, key: str) -> ReportSection:
        for item in self.sections:
            if item.key == key:
                return item
        raise KeyError(key)

    def editor_system_message(self) -> str:
        if self.use_legacy_prompts:
            return EDITOR_SYSTEM_MESSAGE
        return (
            "You are an expert report editor that compiles research briefings into a "
            "structured report. You never give investment advice."
        )

    def sweep_system_message(self) -> str:
        return CONTENT_SWEEP_SYSTEM_MESSAGE

    def compile_prompt(self) -> str:
        if self.use_legacy_prompts:
            return COMPILE_CONTENT_PROMPT
        headers = "\n\n".join(
            f"## {section.title}\n[{section.title} content with ### subsections]"
            for section in self.sections
        )
        header_rules = "\n".join(f"   - ## {section.title}" for section in self.sections)
        return (
            "You are compiling a comprehensive research report about {company}.\n\n"
            "Compiled briefings:\n{combined_content}\n\n"
            "Create a deep, comprehensive, and thorough report on {company} "
            f"({self.subject_label}) in the {{industry}} space, with geographic context "
            "{{hq_location}}, that:\n"
            "1. Integrates information from all sections into a cohesive non-repetitive narrative\n"
            "2. Maintains important details from each section\n"
            "3. Logically organizes information and removes transitional commentary / explanations\n"
            "4. Uses clear section headers and structure\n"
            "5. Stays descriptive and sourced. Do not give investment advice, price targets, or buy/sell/hold recommendations.\n\n"
            "Formatting rules:\n"
            "Strictly enforce this EXACT document structure:\n\n"
            f"# {{company}} {self.title_suffix}\n\n"
            f"{headers}\n\n"
            "Return the report in clean markdown format. No explanations or commentary.\n"
            "The document MUST ONLY use these exact ## headers in this order:\n"
            f"{header_rules}\n"
        )

    def sweep_prompt(self) -> str:
        if self.use_legacy_prompts:
            return CONTENT_SWEEP_PROMPT
        header_blocks = "\n\n".join(
            f"## {section.title}\n[{section.title} content with ### subsections]"
            for section in self.sections
        )
        header_rules = "\n".join(f"   - ## {section.title}" for section in self.sections)
        return (
            "You are an expert briefing editor. You are given a report on {company}.\n\n"
            "Current report:\n{content}\n\n"
            "1. Remove redundant or repetitive information\n"
            "2. Remove information that is not relevant to {company} "
            f"({self.subject_label}; industry context {{industry}}; location or region {{hq_location}}).\n"
            "3. Remove sections lacking substantial content\n"
            "4. Remove any meta-commentary (e.g. \"Here is the news...\")\n"
            "5. Do not add investment advice, ratings, price targets, or buy, sell, or hold recommendations.\n\n"
            "Strictly enforce this document structure:\n\n"
            f"{header_blocks}\n\n"
            "## References\n"
            "[References in MLA format - PRESERVE EXACTLY AS PROVIDED]\n\n"
            "Critical rules:\n"
            f"1. The document MUST start with \"# {{company}} {self.title_suffix}\"\n"
            "2. The document MUST ONLY use these exact ## headers in this order:\n"
            f"{header_rules}\n"
            "   - ## References\n"
            "3. NO OTHER ## HEADERS ARE ALLOWED\n"
            "4. Use ### for subsections inside each section\n"
            "5. Never use code blocks\n"
            "6. Never use more than one blank line between sections\n"
            "7. Format all bullet points with *\n"
            "8. Add one blank line before and after each section/list\n"
            "9. DO NOT CHANGE the format of the references section\n"
            "10. Do not add a disclaimer section; it is appended later\n\n"
            "Return the polished report in flawless markdown format. No explanation.\n"
        )

    def to_public_dict(self) -> dict:
        return {
            "id": self.id,
            "label": self.label,
            "description": self.description,
            "hero": self.hero,
            "subject_label": self.subject_label,
            "subject_placeholder": self.subject_placeholder,
            "url_label": self.url_label,
            "url_placeholder": self.url_placeholder,
            "location_label": self.location_label,
            "location_placeholder": self.location_placeholder,
            "industry_label": self.industry_label,
            "industry_placeholder": self.industry_placeholder,
            "sections": [
                {"key": section.key, "label": section.label, "title": section.title}
                for section in self.sections
            ],
        }


_SHARED_BRIEFING_RULES = """
Rules:
* Each bullet must be a single, complete fact supported by the documents
* Never mention "no information found" or "no data available"
* No paragraphs, only bullet points
* Do not give investment advice, price targets, or buy/sell/hold recommendations
* Provide only the briefing. No explanations or commentary."""


def _earnings_templates() -> ReportTemplate:
    return ReportTemplate(
        id="earnings",
        label="Earnings & filings",
        description="Recent results, filings, guidance, and peer context.",
        title_suffix="Earnings and Filings Review",
        hero="Review an issuer's recent earnings, filings, guidance, and peer context.",
        subject_label="Issuer",
        subject_placeholder="Which issuer should we review?",
        url_label="Issuer URL",
        url_placeholder="example.com",
        location_label="Headquarters",
        location_placeholder="City, Country",
        industry_label="Industry",
        industry_placeholder="e.g. Software, Retail",
        query_system=(
            "You are researching {company}, an issuer in the {industry} industry, "
            "based in {hq_location}, for an earnings and filings review."
        ),
        query_guidelines=(
            "\nImportant Guidelines:\n"
            "- Focus ONLY on {company}-specific filings, results, and peer comparisons\n"
            "- Make queries very brief and to the point\n"
            "- Provide exactly 2 search queries (one per line), with no hyphens or dashes\n"
            "- DO NOT make assumptions about the industry - use only the provided industry information"
        ),
        sections=(
            ReportSection(
                key="company",
                title="Business and Filing Context",
                label="Filings",
                search_topic="general",
                query_prompt="""Generate queries on the filing and business context of {company} in the {industry} industry such as:
- Latest annual report, 10-K, 20-F, or equivalent filing
- Business description, segments, and risk factors disclosed in filings
- Management discussion of recent results""",
                briefing_prompt="""Create a filing-focused briefing for {company}, a {industry} issuer based in {hq_location}.
Key requirements:
1. Structure using these headers and bullet points:

### Business described in filings
* State the business description and reporting segments found in filings or the annual report

### Filing risk factors
* List specific risk factors named in recent filings

### Management discussion
* List points management made about recent performance

2. Prefer primary filings and the company's own releases over commentary
""" + _SHARED_BRIEFING_RULES,
            ),
            ReportSection(
                key="financial",
                title="Earnings and Results",
                label="Results",
                search_topic="finance",
                query_prompt="""Generate queries on the recent earnings and reported financial results of {company} in the {industry} industry such as:
- Latest quarterly or annual earnings results and guidance
- Revenue, margins, cash flow, and balance sheet highlights
- Earnings call or filing commentary on outlook""",
                briefing_prompt="""Create an earnings briefing for {company}, a {industry} issuer based in {hq_location}.
Key requirements:
1. Structure using these headers and bullet points:

### Reported results
* List reported revenue, earnings, margins, or cash flow with the period

### Guidance and outlook
* List guidance or outlook statements with the period

### Capital and balance sheet
* List material balance sheet, cash, or capital return facts with the period

2. Include specific numbers and the reporting period when the documents provide them
3. Never repeat the same result under two periods
""" + _SHARED_BRIEFING_RULES,
            ),
            ReportSection(
                key="industry",
                title="Peer and Sector Context",
                label="Peers",
                search_topic="general",
                query_prompt="""Generate queries comparing {company} with peers in the {industry} industry such as:
- Named competitors and how their latest results differed
- Sector demand, pricing, and regulatory context for the same period
- Relative scale or positioning described by filings or primary coverage""",
                briefing_prompt="""Create a peer and sector briefing for {company}, a {industry} issuer based in {hq_location}.
Key requirements:
1. Structure using these headers and bullet points:

### Named peers
* List named peers and the comparison made in the documents

### Sector conditions
* List demand, pricing, cost, or regulatory conditions cited for the period

### Relative position
* List statements about {company}'s position versus peers

2. Name the peer or source period in each bullet
""" + _SHARED_BRIEFING_RULES,
            ),
            ReportSection(
                key="news",
                title="Filings and Developments",
                label="Developments",
                search_topic="news",
                query_prompt="""Generate queries on recent filings, earnings releases, and developments for {company} such as:
- Earnings release and subsequent guidance changes
- Material current reports or equivalent disclosures
- Credible reporting on the latest results""",
                briefing_prompt="""Create a developments briefing for {company}, a {industry} issuer based in {hq_location}.
Key requirements:
1. Structure using these headers and bullet points:

### Earnings releases
* List recent earnings releases or guidance updates, newest first

### Other disclosures
* List other material disclosures found in the documents

### Subsequent coverage
* List factual follow-up reporting, newest first

2. One event per bullet point
3. Include the date or period when the documents provide it
""" + _SHARED_BRIEFING_RULES,
            ),
        ),
    )


def _macro_template() -> ReportTemplate:
    return ReportTemplate(
        id="macro",
        label="Macro & sector",
        description="Sector structure, macro drivers, regulation, and recent developments.",
        title_suffix="Macro and Sector Overview",
        hero="Map a sector or theme: structure, macro drivers, regulation, and recent developments.",
        subject_label="Sector or theme",
        subject_placeholder="e.g. Southeast Asia digital banking, US semiconductors",
        url_label="Reference URL",
        url_placeholder="Optional source or association site",
        location_label="Region",
        location_placeholder="e.g. Global, United States, Southeast Asia",
        industry_label="Related industry",
        industry_placeholder="e.g. Semiconductors, Payments",
        query_system=(
            "You are researching the sector or theme {company}. "
            "Industry context: {industry}. Region or location context: {hq_location}."
        ),
        query_guidelines=(
            "\nImportant Guidelines:\n"
            "- Focus ONLY on the sector, theme, or market named {company}\n"
            "- Make queries very brief and to the point\n"
            "- Provide exactly 2 search queries (one per line), with no hyphens or dashes\n"
            "- Use only the provided region and industry context\n"
            "- Do not turn the subject into a single-company profile unless the subject is itself a company"
        ),
        sections=(
            ReportSection(
                key="company",
                title="Sector Snapshot",
                label="Sector",
                search_topic="general",
                query_prompt="""Generate queries that describe the {company} sector or theme, with industry context {industry} and region {hq_location}:
- What the sector includes and the main types of participants
- Current size, growth, or cycle position with a year
- Structural features a reader needs before the macro drivers""",
                briefing_prompt="""Create a sector snapshot for {company} ({industry}) focused on {hq_location}.
Key requirements:
1. Structure using these headers and bullet points:

### Scope
* State what this sector or theme includes

### Participants
* List the main types of participants named in the documents

### Scale and cycle
* List size, growth, or cycle facts with the year or period

2. Treat {company} as a sector or theme, not as a single firm, unless the documents show that it is a firm
""" + _SHARED_BRIEFING_RULES,
            ),
            ReportSection(
                key="financial",
                title="Macro Backdrop",
                label="Macro",
                search_topic="general",
                query_prompt="""Generate queries on the macroeconomic backdrop for {company} in {hq_location}, industry context {industry}:
- Rates, inflation, growth, FX, or commodity variables that move this sector
- Recent official data or central bank communication
- How those variables are affecting demand, funding, or costs""",
                briefing_prompt="""Create a macro backdrop briefing for the {company} theme ({industry}) in {hq_location}.
Key requirements:
1. Structure using these headers and bullet points:

### Macro variables
* List rates, inflation, growth, FX, or commodity facts with the period

### Official sources
* List the official release, central bank, or statistical source named in the documents

### Transmission
* List how the documents connect those variables to demand, funding, or costs

2. Include the period and the named source when the documents provide them
""" + _SHARED_BRIEFING_RULES,
            ),
            ReportSection(
                key="industry",
                title="Structure, Drivers, and Regulation",
                label="Structure",
                search_topic="general",
                query_prompt="""Generate queries on the structure, drivers, and regulation of {company} in {hq_location}, industry context {industry}:
- Demand drivers and constraints
- Regulation, policy, and trade rules
- Competitive structure and barriers to entry""",
                briefing_prompt="""Create a structure and regulation briefing for {company} ({industry}) in {hq_location}.
Key requirements:
1. Structure using these headers and bullet points:

### Demand drivers
* List specific demand drivers or constraints

### Regulation and policy
* List named rules, policies, or trade measures

### Competitive structure
* List facts about concentration, barriers, or business models

2. Name the jurisdiction when the documents provide it
""" + _SHARED_BRIEFING_RULES,
            ),
            ReportSection(
                key="news",
                title="Recent Developments",
                label="Developments",
                search_topic="news",
                query_prompt="""Generate queries on recent developments in {company} in {hq_location}, industry context {industry}:
- News from the past year that changed the sector outlook
- Policy, technology, or demand shocks
- Primary sources a reader can check""",
                briefing_prompt="""Create a recent-developments briefing for {company} ({industry}) in {hq_location}.
Key requirements:
1. Structure using these headers and bullet points:

### Policy and regulation
* List recent policy or regulatory developments, newest first

### Demand and technology
* List recent demand, technology, or supply developments

### Sources to check
* List primary sources named in the documents

2. One development per bullet point
3. Include the date or period when the documents provide it
""" + _SHARED_BRIEFING_RULES,
            ),
        ),
    )


def _crypto_template() -> ReportTemplate:
    return ReportTemplate(
        id="crypto",
        label="Crypto due diligence",
        description="Tokenomics, team, on-chain and market data sources, and risks.",
        title_suffix="Crypto Due Diligence",
        hero="Review a crypto project's tokenomics, team, market and on-chain data sources, and risks.",
        subject_label="Project or token",
        subject_placeholder="e.g. Ethereum, a protocol, or a token ticker",
        url_label="Project URL",
        url_placeholder="project.org",
        location_label="Primary jurisdiction",
        location_placeholder="e.g. Global, Cayman Islands, United States",
        industry_label="Category",
        industry_placeholder="e.g. Smart contract platform, DEX, stablecoin",
        query_system=(
            "You are researching {company}, a crypto project or token. "
            "Category: {industry}. Jurisdiction or base: {hq_location}."
        ),
        query_guidelines=(
            "\nImportant Guidelines:\n"
            "- Focus ONLY on the project or token named {company}\n"
            "- Make queries very brief and to the point\n"
            "- Provide exactly 2 search queries (one per line), with no hyphens or dashes\n"
            "- Prefer official docs, audits, explorers, and primary market-data pages\n"
            "- DO NOT make assumptions about the category - use only the provided category information"
        ),
        sections=(
            ReportSection(
                key="company",
                title="Project Overview",
                label="Project",
                search_topic="general",
                query_prompt="""Generate queries on the project fundamentals of {company} in the {industry} category such as:
- What the project does and who uses it
- Official site, whitepaper, or documentation
- History and current product status""",
                briefing_prompt="""Create a project overview for {company}, a {industry} crypto project associated with {hq_location}.
Key requirements:
1. Start with: "{company} is a [what] that [does what] for [whom]"
2. Structure using these headers and bullet points:

### Product
* List what the protocol or product does
* List who uses it, as stated in the documents

### Documentation
* List the official site, whitepaper, or docs named in the documents

### Status
* List history or current product-status facts

3. Do not describe price performance in this section
""" + _SHARED_BRIEFING_RULES,
            ),
            ReportSection(
                key="financial",
                title="Tokenomics",
                label="Tokenomics",
                search_topic="general",
                query_prompt="""Generate queries on the tokenomics of {company} such as:
- Token supply, emissions, burns, and allocation
- Utility, staking, fees, and value accrual
- Unlock, vesting, and distribution schedule""",
                briefing_prompt="""Create a tokenomics briefing for {company}, a {industry} crypto project associated with {hq_location}.
Key requirements:
1. Structure using these headers and bullet points:

### Supply and emissions
* List supply, emission, burn, or allocation facts with the figure and date when available

### Utility and value accrual
* List how the token is used and whether fees, staking, or burns are described

### Unlocks and distribution
* List vesting, unlock, or holder-distribution facts

2. Include numbers only when the documents state them
3. Name the token symbol when the documents state it
""" + _SHARED_BRIEFING_RULES,
            ),
            ReportSection(
                key="industry",
                title="Team and Ecosystem",
                label="Team",
                search_topic="general",
                query_prompt="""Generate queries on the team, governance, backers, and ecosystem of {company} such as:
- Founders and core contributors
- Governance process and treasury
- Investors, grants, and notable ecosystem projects""",
                briefing_prompt="""Create a team and ecosystem briefing for {company}, a {industry} crypto project associated with {hq_location}.
Key requirements:
1. Structure using these headers and bullet points:

### Team
* List named founders or core contributors and their stated roles

### Backers and governance
* List named backers, governance bodies, or treasury facts

### Ecosystem
* List notable integrations, chains, or ecosystem projects named in the documents

2. Do not invent anonymous team members
""" + _SHARED_BRIEFING_RULES,
            ),
            ReportSection(
                key="news",
                title="Market Data, Sources, and Risks",
                label="Risks",
                search_topic="news",
                query_prompt="""Generate queries on market data, on-chain data sources, and risks for {company} such as:
- Where price, volume, supply, and on-chain activity are published
- Audits, exploits, outages, or regulatory actions
- Concentration, liquidity, smart contract, and governance risks""",
                briefing_prompt="""Create a market-data and risk briefing for {company}, a {industry} crypto project associated with {hq_location}.
Key requirements:
1. Structure using these headers and bullet points:

### Market data
* List price, volume, liquidity, or supply facts and the date or venue

### On-chain and market data sources
* List explorers, dashboards, exchanges, or data sites the documents point to

### Risks
* List audit findings, exploits, outages, regulatory actions, concentration, liquidity, smart contract, or governance risks described in the documents

2. One fact per bullet point
3. Name the source or venue when the documents provide it
4. Do not turn a risk list into a recommendation
""" + _SHARED_BRIEFING_RULES,
            ),
        ),
    )


def _company_template() -> ReportTemplate:
    return ReportTemplate(
        id="company",
        label="Company briefing",
        description="Business, industry, financial context, and recent news.",
        title_suffix="Research Report",
        hero=(
            "Research a company's business, industry, financial context, and recent news, "
            "then export a sourced briefing."
        ),
        subject_label="Company Name",
        subject_placeholder="Which company would you like to research?",
        url_label="Company URL",
        url_placeholder="example.com",
        location_label="Company HQ",
        location_placeholder="City, Country",
        industry_label="Company Industry",
        industry_placeholder="e.g. Technology, Healthcare",
        query_system=(
            "You are researching {company}, a company in the {industry} industry, "
            "headquartered in {hq_location}."
        ),
        query_guidelines=QUERY_FORMAT_GUIDELINES,
        use_legacy_prompts=True,
        sections=(
            ReportSection(
                key="company",
                title="Company Overview",
                label="Company",
                search_topic="general",
                query_prompt=COMPANY_ANALYZER_QUERY_PROMPT,
                briefing_prompt=COMPANY_BRIEFING_PROMPT,
            ),
            ReportSection(
                key="industry",
                title="Industry Overview",
                label="Industry",
                search_topic="general",
                query_prompt=INDUSTRY_ANALYZER_QUERY_PROMPT,
                briefing_prompt=INDUSTRY_BRIEFING_PROMPT,
            ),
            ReportSection(
                key="financial",
                title="Financial Overview",
                label="Financial",
                search_topic="finance",
                query_prompt=FINANCIAL_ANALYZER_QUERY_PROMPT,
                briefing_prompt=FINANCIAL_BRIEFING_PROMPT,
            ),
            ReportSection(
                key="news",
                title="News",
                label="News",
                search_topic="news",
                query_prompt=NEWS_SCANNER_QUERY_PROMPT,
                briefing_prompt=NEWS_BRIEFING_PROMPT,
            ),
        ),
    )


TEMPLATES: dict[str, ReportTemplate] = {
    template.id: template
    for template in (
        _company_template(),
        _earnings_templates(),
        _macro_template(),
        _crypto_template(),
    )
}


def normalize_template_id(template_id: str | None) -> str:
    """Return a known template id. Blank means the default company briefing."""
    if template_id is None or str(template_id).strip() == "":
        return DEFAULT_TEMPLATE_ID
    key = str(template_id).strip().lower()
    if key not in TEMPLATES:
        known = ", ".join(TEMPLATES)
        raise UnknownReportTemplate(
            f"Unknown report template '{template_id}'. Expected one of: {known}."
        )
    return key


def get_template(template_id: str | None) -> ReportTemplate:
    return TEMPLATES[normalize_template_id(template_id)]


def section_for_analyst(state: dict, analyst_type: str) -> ReportSection:
    template = get_template(state.get("report_template"))
    key = _ANALYST_KEYS.get(analyst_type, "company")
    return template.section(key)


def public_templates() -> list[dict]:
    return [template.to_public_dict() for template in TEMPLATES.values()]
