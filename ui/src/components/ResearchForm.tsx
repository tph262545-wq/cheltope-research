import { useState, useEffect, useRef } from 'react';
import { ArrowUpRight, Building2, Eye, EyeOff, Factory, Globe, KeyRound, Loader2, Search } from 'lucide-react';
import LocationInput from './LocationInput';
import ExamplePopup, { EXAMPLE_COMPANIES } from './ExamplePopup';
import type { ExampleCompany } from './ExamplePopup';
import type { ReportTemplateInfo } from '../templates';

interface FormFields {
  companyName: string;
  companyUrl: string;
  companyHq: string;
  companyIndustry: string;
  tavilyApiKey: string;
}

interface FormData extends FormFields {
  reportTemplate: string;
}

const EARNINGS_EXAMPLES = EXAMPLE_COMPANIES.filter((company) =>
  ["Apple", "Microsoft", "Nvidia", "Amazon", "Tesla", "Google"].includes(company.name)
);

const MACRO_EXAMPLES: ExampleCompany[] = [
  { name: "US semiconductors", url: "", hq: "United States", industry: "Semiconductors", logo: false },
  { name: "Global payments", url: "", hq: "Global", industry: "Payments", logo: false },
  { name: "Southeast Asia digital banking", url: "", hq: "Southeast Asia", industry: "Banking", logo: false },
];

const CRYPTO_EXAMPLES: ExampleCompany[] = [
  { name: "Ethereum", url: "ethereum.org", hq: "Global", industry: "Smart contract platform", logo: false },
  { name: "Solana", url: "solana.com", hq: "Global", industry: "Smart contract platform", logo: false },
  { name: "Uniswap", url: "uniswap.org", hq: "Global", industry: "Decentralized exchange", logo: false },
];

function examplesFor(templateId: string): ExampleCompany[] {
  if (templateId === "earnings") return EARNINGS_EXAMPLES;
  if (templateId === "macro") return MACRO_EXAMPLES;
  if (templateId === "crypto") return CRYPTO_EXAMPLES;
  return EXAMPLE_COMPANIES;
}

interface ResearchFormProps {
  onSubmit: (formData: FormData) => Promise<void>;
  isResearching: boolean;
  glassStyle: {
    card: string;
    input: string;
  };
  loaderColor: string;
  templates: ReportTemplateInfo[];
  templateId: string;
  onTemplateChange: (id: string) => void;
  serverTavily?: boolean;
}

const ResearchForm = ({
  onSubmit,
  isResearching,
  glassStyle,
  loaderColor,
  templates,
  templateId,
  onTemplateChange,
  serverTavily = false,
}: ResearchFormProps) => {
  const selectedTemplate = templates.find((template) => template.id === templateId) ?? templates[0];
  const templateExamples = examplesFor(selectedTemplate?.id ?? "company");
  const [formData, setFormData] = useState<FormFields>({
    companyName: "",
    companyUrl: "",
    companyHq: "",
    companyIndustry: "",
    tavilyApiKey: "",
  });
  const [isTavilyKeyVisible, setIsTavilyKeyVisible] = useState(false);
  
  const [examplesOpen, setExamplesOpen] = useState(false);
  const [isExamplesClosing, setIsExamplesClosing] = useState(false);
  const [suggestedExamples, setSuggestedExamples] = useState<ExampleCompany[]>([]);
  const companyFieldRef = useRef<HTMLDivElement>(null);
  const companyInputRef = useRef<HTMLInputElement>(null);
  const closeExamplesTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const isHoveringCompanyInput = useRef(false);
  const isHoveringCompanyPicker = useRef(false);

  const cancelExamplesClose = () => {
    if (closeExamplesTimer.current) clearTimeout(closeExamplesTimer.current);
    closeExamplesTimer.current = null;
  };

  const closeExamples = () => {
    cancelExamplesClose();
    setIsExamplesClosing(true);
    closeExamplesTimer.current = setTimeout(() => {
      setExamplesOpen(false);
      setIsExamplesClosing(false);
      closeExamplesTimer.current = null;
    }, 180);
  };

  const closeExamplesWhenPointerLeaves = () => {
    cancelExamplesClose();
    closeExamplesTimer.current = setTimeout(() => {
      if (!isHoveringCompanyInput.current && !isHoveringCompanyPicker.current) {
        closeExamples();
      }
    }, 60);
  };

  const handleCompanyInputEnter = () => {
    isHoveringCompanyInput.current = true;
    openExamples();
  };

  const handleCompanyInputLeave = () => {
    isHoveringCompanyInput.current = false;
    closeExamplesWhenPointerLeaves();
  };

  const handleCompanyPickerEnter = () => {
    isHoveringCompanyPicker.current = true;
    openExamples();
  };

  const handleCompanyPickerLeave = () => {
    isHoveringCompanyPicker.current = false;
    closeExamplesWhenPointerLeaves();
  };

  const openExamples = () => {
    cancelExamplesClose();
    setIsExamplesClosing(false);
    if (!isResearching && !examplesOpen) {
      const pool = examplesFor(templateId);
      setSuggestedExamples([...pool].sort(() => Math.random() - 0.5).slice(0, Math.min(8, pool.length)));
      setExamplesOpen(true);
    }
  };

  useEffect(() => {
    setExamplesOpen(false);
    setSuggestedExamples([]);
  }, [templateId]);

  useEffect(() => {
    const dismissOutside = (event: PointerEvent) => {
      if (event.target instanceof Node && !companyFieldRef.current?.contains(event.target)) {
        closeExamples();
      }
    };
    document.addEventListener('pointerdown', dismissOutside);
    return () => {
      document.removeEventListener('pointerdown', dismissOutside);
      if (closeExamplesTimer.current) clearTimeout(closeExamplesTimer.current);
    };
  }, []);

  const matchingExamples = formData.companyName.trim()
    ? templateExamples.filter(company => company.name.toLowerCase().includes(formData.companyName.toLowerCase().trim()))
    : suggestedExamples;

  // Animation states
  const [showExampleSuggestion, setShowExampleSuggestion] = useState(true);
  const [wasResearching, setWasResearching] = useState(false);
  
  // Hide example suggestion when form is filled
  useEffect(() => {
    if (formData.companyName) {
      setShowExampleSuggestion(false);
    } else {
      setShowExampleSuggestion(true);
    }
  }, [formData.companyName]);

  // Track research state changes to show example popup when research completes
  useEffect(() => {
    // If we were researching and now we're not, research just completed
    if (wasResearching && !isResearching) {
      // Add a slight delay to let animations complete
      setTimeout(() => {
        // Reset form fields to empty values
        setFormData((previous) => ({
          companyName: "",
          companyUrl: "",
          companyHq: "",
          companyIndustry: "",
          tavilyApiKey: previous.tavilyApiKey,
        }));
        
        // Show the example suggestion again
        setShowExampleSuggestion(true);
      }, 1000);
    }
    
    // Update tracking state
    setWasResearching(isResearching);
  }, [isResearching, wasResearching]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    await onSubmit({ ...formData, reportTemplate: templateId });
  };
  
  const fillExampleData = (example: ExampleCompany, startResearch = true) => {
    if (isResearching) return;
    const newFormData = {
      companyName: example.name,
      companyUrl: example.url,
      companyHq: example.hq,
      companyIndustry: example.industry,
      tavilyApiKey: formData.tavilyApiKey,
      reportTemplate: templateId,
    };
    cancelExamplesClose();
    setFormData(newFormData);
    if (!startResearch) companyInputRef.current?.focus();
    closeExamples();
    if (startResearch) onSubmit(newFormData);
  };

  return (
    <div className="relative">
      {/* Main Form */}
      <div className={`${glassStyle.card} research-form`}>
        <form onSubmit={handleSubmit} className="space-y-6">
          <div className="space-y-6">
            <fieldset className="template-picker">
              <legend className="field-label">Report template</legend>
              <div className="template-grid" role="listbox" aria-label="Report template">
                {templates.map((template) => (
                  <button
                    key={template.id}
                    type="button"
                    role="option"
                    aria-selected={template.id === templateId}
                    className="template-option"
                    onClick={() => onTemplateChange(template.id)}
                    disabled={isResearching}
                  >
                    <strong>{template.label}</strong>
                    <span>{template.description}</span>
                  </button>
                ))}
              </div>
            </fieldset>
            <div className="tavily-key-field">
              <div className="tavily-key-heading">
                <label htmlFor="tavilyApiKey" className="field-label">
                  Tavily API Key{" "}
                  {serverTavily ? (
                    <span className="optional-label">Optional</span>
                  ) : (
                    <span className="text-gray-900/70">*</span>
                  )}
                </label>
                <a href="https://app.tavily.com" target="_blank" rel="noopener noreferrer" className="settings-link">
                  Get a key <ArrowUpRight size={13} />
                </a>
              </div>
              <div className="relative">
                <KeyRound className="absolute left-4 top-1/2 -translate-y-1/2 h-5 w-5 stroke-[#2677FF] z-10" strokeWidth={1.5} />
                <input
                  required={!serverTavily}
                  id="tavilyApiKey"
                  type={isTavilyKeyVisible ? 'text' : 'password'}
                  autoComplete="off"
                  value={formData.tavilyApiKey}
                  onChange={(event) => setFormData((previous) => ({ ...previous, tavilyApiKey: event.target.value }))}
                  className={`${glassStyle.input} tavily-key-input`}
                  placeholder={serverTavily ? "Leave blank to use the server key" : "Enter your Tavily API key"}
                />
                <button
                  type="button"
                  className="tavily-key-visibility"
                  onClick={() => setIsTavilyKeyVisible((visible) => !visible)}
                  aria-label={isTavilyKeyVisible ? 'Hide Tavily API key' : 'Show Tavily API key'}
                >
                  {isTavilyKeyVisible ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
              <p className="tavily-key-help">
                {serverTavily
                  ? "Leave this blank to use the server search key. A key typed here is used only for this session and is never stored."
                  : "Used only for this research session and never stored."}
              </p>
            </div>
            {/* Company Name */}
            <div className="relative group company-primary"
              ref={companyFieldRef}
              onKeyDown={(event) => { if (event.key === 'Escape') { event.stopPropagation(); closeExamples(); } }}
            >
              <label
                htmlFor="companyName"
                className="field-label"
              >
                {selectedTemplate?.subjectLabel ?? "Company Name"} <span className="text-gray-900/70">*</span>
              </label>
              <div className="relative">
                <Building2 className="absolute left-4 top-1/2 -translate-y-1/2 h-5 w-5 stroke-[#2677FF] transition-all duration-200 group-hover:stroke-[#8FBCFA] z-10" strokeWidth={1.5} />
                <input
                  required
                  ref={companyInputRef}
                  onMouseEnter={handleCompanyInputEnter}
                  onMouseLeave={handleCompanyInputLeave}
                  onFocus={openExamples}
                  autoComplete="off"
                  aria-expanded={examplesOpen && matchingExamples.length > 0}
                  aria-controls="company-examples"
                  id="companyName"
                  type="text"
                  value={formData.companyName}
                  onChange={(e) => {
                    setFormData((prev) => ({ ...prev, companyName: e.target.value }));
                  }}
                  className={`${glassStyle.input} company-name-input`}
                  placeholder={selectedTemplate?.subjectPlaceholder ?? "Which company would you like to research?"}
                />
              </div>
              {examplesOpen && !isResearching && matchingExamples.length > 0 && (
                <div
                  id="company-examples"
                  className={`company-options${isExamplesClosing ? ' company-options--closing' : ''}`}
                  aria-label="Example companies"
                  onMouseEnter={handleCompanyPickerEnter}
                  onMouseLeave={handleCompanyPickerLeave}
                >
                  <p className="company-options-label">Choose an example</p>
                  <div className="company-options-grid">
                    {matchingExamples.map(company => (
                      <button type="button" key={company.name} className="company-option" onClick={() => fillExampleData(company, false)}>
                        {company.logo !== false && (
                          <img src={`/company-logos/${company.name.toLowerCase()}.png`} alt="" width="24" height="24" className="company-logo" />
                        )}
                        <span><strong>{company.name}</strong></span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <div className="company-subfields">
            {/* Company URL */}
            <div className="relative group">
              <label
                htmlFor="companyUrl"
                className="field-label"
              >
                {selectedTemplate?.urlLabel ?? "Company URL"} <span className="optional-label">Optional</span>
              </label>
              <div className="relative">
                <Globe className="absolute left-4 top-1/2 -translate-y-1/2 h-5 w-5 stroke-[#2677FF] transition-all duration-200 group-hover:stroke-[#8FBCFA] z-10" strokeWidth={1.5} />
                <input
                  id="companyUrl"
                  type="text"
                  value={formData.companyUrl}
                  onChange={(e) =>
                    setFormData((prev) => ({
                      ...prev,
                      companyUrl: e.target.value,
                    }))
                  }
                  className={`${glassStyle.input}`}
                  placeholder={selectedTemplate?.urlPlaceholder ?? "example.com"}
                />
              </div>
            </div>

            {/* Company HQ */}
            <div className="relative group">
              <label
                htmlFor="companyHq"
                className="field-label"
              >
                {selectedTemplate?.locationLabel ?? "Company HQ"} <span className="optional-label">Optional</span>
              </label>
              <LocationInput
                value={formData.companyHq}
                onChange={(value) =>
                  setFormData((prev) => ({
                    ...prev,
                    companyHq: value,
                  }))
                }
                className={`${glassStyle.input}`}
                placeholder={selectedTemplate?.locationPlaceholder ?? "City, Country"}
              />
            </div>

            {/* Company Industry */}
            <div className="relative group">
              <label
                htmlFor="companyIndustry"
                className="field-label"
              >
                {selectedTemplate?.industryLabel ?? "Company Industry"} <span className="optional-label">Optional</span>
              </label>
              <div className="relative">
                <Factory className="absolute left-4 top-1/2 -translate-y-1/2 h-5 w-5 stroke-[#2677FF] transition-all duration-200 group-hover:stroke-[#8FBCFA] z-10" strokeWidth={1.5} />
                <input
                  id="companyIndustry"
                  type="text"
                  value={formData.companyIndustry}
                  onChange={(e) =>
                    setFormData((prev) => ({
                      ...prev,
                      companyIndustry: e.target.value,
                    }))
                  }
                  className={`${glassStyle.input}`}
                  placeholder={selectedTemplate?.industryPlaceholder ?? "e.g. Technology, Healthcare"}
                />
              </div>
            </div>
            </div>
          </div>

          <button
            type="submit"
            disabled={isResearching || !formData.companyName.trim() || (!serverTavily && !formData.tavilyApiKey.trim())}
            className="research-submit"
          >
            <div className="flex items-center justify-center gap-2">
              {isResearching ? (
                <>
                  <Loader2 className="animate-spin -ml-1 mr-2 h-5 w-5 loader-icon" style={{ stroke: loaderColor }} />
                  <span className="text-sm font-medium">Researching...</span>
                </>
              ) : (
                <>
                  <Search className="-ml-1 mr-2 h-4 w-4" />
                  <span className="text-sm font-medium">Start Research</span>
                </>
              )}
            </div>
          </button>
        </form>
      </div>
      {/* Example Suggestion */}
      <ExamplePopup
        visible={showExampleSuggestion && !isResearching}
        examples={templateId === "company" ? EXAMPLE_COMPANIES.slice(0, 8) : templateExamples}
        hint={templateId === "company" || templateId === "earnings" ? "Try researching" : "Try an example"}
        onExampleSelect={(example) => fillExampleData(example)}
      />

    </div>
  );
};

export default ResearchForm;
