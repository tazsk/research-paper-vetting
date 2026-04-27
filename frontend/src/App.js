import React, { useMemo, useState } from "react";
import "./App.css";

const demoResponse = {
  paper_title: "Large Language Models for Scientific Claim Verification",
  overall_score: 72,
  overall_summary:
    "The paper is fairly clear and reasonably argued, but several claims appear under-supported and the abstract slightly overstates the results.",
  modules: {
    citation_worthiness: {
      score: 61,
      verdict: "Needs Attention",
      summary: "Three claim-like sentences may need supporting citations.",
      highlights: [
        "Claim about state-of-the-art performance is not followed by a citation.",
        "Background statement on prior work appears unsupported.",
        "One dataset description sounds factual but lacks attribution.",
      ],
    },
    argument_quality: {
      score: 74,
      verdict: "Moderate",
      summary:
        "The conclusion is mostly supported, though one leap from results to generalization is noticeable.",
      highlights: [
        "Main conclusion aligns with reported metrics.",
        "Broader applicability claim is only partially justified.",
      ],
    },
    headline_accuracy: {
      score: 68,
      verdict: "Slight Overclaim",
      summary:
        "The title and abstract are mostly consistent, but the wording is a bit stronger than the reported evidence.",
      highlights: [
        "Abstract implies broad generalization across domains.",
        "Results appear limited to the evaluated benchmark setting.",
      ],
    },
    cognitive_load: {
      score: 79,
      verdict: "Medium",
      summary: "Readability is decent, but jargon density is moderately high.",
      details: {
        readability_score: 0.76,
        jargon_density: 0.58,
        structural_complexity: 0.54,
      },
      highlights: [
        "Sentence length is manageable.",
        "Technical terminology may challenge non-experts.",
      ],
    },
    peer_review_predictor: {
      score: 70,
      verdict: "Mixed",
      summary:
        "Likely reviewer concerns center on evidence support and scope of claims.",
      strengths: ["Clear task framing", "Relevant benchmark evaluation"],
      concerns: ["Some unsupported statements", "Limited discussion of limitations"],
    },
  },
};

function prettyName(key) {
  return key
    .split("_")
    .map((s) => s.charAt(0).toUpperCase() + s.slice(1))
    .join(" ");
}

function scoreClass(score) {
  if (score >= 80) return "score-good";
  if (score >= 60) return "score-medium";
  return "score-bad";
}

function ModuleCard({ name, data }) {
  return (
    <div className="card module-card">
      <div className="card-header">
        <div>
          <h3>{prettyName(name)}</h3>
          <p className="muted">{data.summary}</p>
        </div>
        <span className="badge">{data.verdict}</span>
      </div>

      <div className="score-row">
        <span>Score</span>
        <span className={scoreClass(data.score)}>{data.score}/100</span>
      </div>

      <div className="progress-bar">
        <div
          className={`progress-fill ${scoreClass(data.score)}`}
          style={{ width: `${data.score}%` }}
        />
      </div>

      {data.details && (
        <div className="details-grid">
          {Object.entries(data.details).map(([k, v]) => (
            <div key={k} className="detail-box">
              <div className="detail-label">{prettyName(k)}</div>
              <div className="detail-value">
                {typeof v === "number" ? v.toFixed(2) : String(v)}
              </div>
            </div>
          ))}
        </div>
      )}

      {data.highlights && data.highlights.length > 0 && (
        <div className="section-block">
          <h4>Highlights</h4>
          <ul>
            {data.highlights.map((item, idx) => (
              <li key={idx}>{item}</li>
            ))}
          </ul>
        </div>
      )}

      {data.strengths && (
        <div className="two-col">
          <div className="sub-box good-box">
            <h4>Strengths</h4>
            <ul>
              {data.strengths.map((s, i) => (
                <li key={i}>{s}</li>
              ))}
            </ul>
          </div>
          <div className="sub-box warn-box">
            <h4>Reviewer Concerns</h4>
            <ul>
              {data.concerns?.map((c, i) => (
                <li key={i}>{c}</li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </div>
  );
}

export default function App() {
  const [paperTitle, setPaperTitle] = useState("");
  const [abstractText, setAbstractText] = useState("");
  const [resultsText, setResultsText] = useState("");
  const [selectedFile, setSelectedFile] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(demoResponse);
  const [useDemo, setUseDemo] = useState(true);

  const canAnalyze = useMemo(() => {
    return (
      !!selectedFile ||
      abstractText.trim().length > 20 ||
      resultsText.trim().length > 20
    );
  }, [selectedFile, abstractText, resultsText]);

  const handleFileChange = (e) => {
    const file = e.target.files?.[0] || null;
    setSelectedFile(file);
    if (file) {
      setPaperTitle(file.name.replace(/\.pdf$/i, ""));
    }
  };

  const handleAnalyze = async () => {
    setError("");
    setLoading(true);

    try {
      if (useDemo) {
        await new Promise((r) => setTimeout(r, 900));
        setResult({
          ...demoResponse,
          paper_title: paperTitle || demoResponse.paper_title,
        });
        setLoading(false);
        return;
      }

      const formData = new FormData();
      if (selectedFile) formData.append("file", selectedFile);
      formData.append("title", paperTitle);
      formData.append("abstract", abstractText);
      formData.append("results", resultsText);

      const apiUrl = process.env.REACT_APP_API_URL || "http://127.0.0.1:5000";
      const res = await fetch(`${apiUrl}/api/analyze-paper`, {
        method: "POST",
        body: formData,
      });

      if (!res.ok) {
        const text = await res.text();
        throw new Error(`Backend error ${res.status}: ${text}`);
      }

      const data = await res.json();
      setResult(data);
    } catch (err) {
      setError(err.message || "Something went wrong.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="app-shell">
      <div className="container">
        <header className="top-header">
          <div>
            <h1>Research Paper Vetting System</h1>
            <p className="muted">
              Upload a research paper or paste its sections to run all five
              modules and generate a structured vetting report.
            </p>
          </div>

          <div className="demo-toggle">
            <div className="demo-label">Mode</div>
            <div className="toggle-buttons">
              <button
                className={useDemo ? "btn primary" : "btn"}
                onClick={() => setUseDemo(true)}
              >
                Demo
              </button>
              <button
                className={!useDemo ? "btn primary" : "btn"}
                onClick={() => setUseDemo(false)}
              >
                Backend
              </button>
            </div>
          </div>
        </header>

        <div className="main-grid">
          <div className="left-column">
            <div className="card">
              <h2>Input Paper</h2>
              <p className="muted">
                Upload a PDF or paste the title, abstract, and results text.
              </p>

              <div className="upload-box">
                <input type="file" accept=".pdf" onChange={handleFileChange} />
                {selectedFile && (
                  <p className="file-name">Selected: {selectedFile.name}</p>
                )}
              </div>

              <input
                className="text-input"
                type="text"
                placeholder="Paper title"
                value={paperTitle}
                onChange={(e) => setPaperTitle(e.target.value)}
              />

              <textarea
                className="text-area"
                placeholder="Paste abstract text here"
                value={abstractText}
                onChange={(e) => setAbstractText(e.target.value)}
              />

              <textarea
                className="text-area"
                placeholder="Paste results or conclusion text here"
                value={resultsText}
                onChange={(e) => setResultsText(e.target.value)}
              />

              <button
                className="btn primary full-width"
                onClick={handleAnalyze}
                disabled={!canAnalyze || loading}
              >
                {loading ? "Analyzing..." : "Analyze Paper"}
              </button>

              {error && <div className="error-box">{error}</div>}
            </div>

            <div className="card">
              <h2>API Contract</h2>
              <pre className="code-block">
{`POST /api/analyze-paper

Input: multipart/form-data
- file: PDF (optional)
- title: string (optional)
- abstract: string (optional)
- results: string (optional)

Output JSON:
{
  "paper_title": "...",
  "overall_score": 72,
  "overall_summary": "...",
  "modules": {
    "citation_worthiness": {"score": 61, "verdict": "Needs Attention", "summary": "...", "highlights": []},
    "argument_quality": {"score": 74, "verdict": "Moderate", "summary": "...", "highlights": []},
    "headline_accuracy": {"score": 68, "verdict": "Slight Overclaim", "summary": "...", "highlights": []},
    "cognitive_load": {"score": 79, "verdict": "Medium", "summary": "...", "details": {}},
    "peer_review_predictor": {"score": 70, "verdict": "Mixed", "summary": "...", "strengths": [], "concerns": []}
  }
}`}
              </pre>
            </div>
          </div>

          <div className="right-column">
            <div className="card summary-card">
              <div className="summary-top">
                <div>
                  <h2>{result?.paper_title || "Awaiting input"}</h2>
                  <p className="muted">
                    Unified vetting report generated from all five modules
                  </p>
                </div>
                <div className="overall-score-box">
                  <div className="muted small">Overall score</div>
                  <div className={scoreClass(result?.overall_score || 0)}>
                    {(result?.overall_score || 0) + "/100"}
                  </div>
                </div>
              </div>

              <p>{result?.overall_summary}</p>

              <div className="progress-bar large">
                <div
                  className={`progress-fill ${scoreClass(result?.overall_score || 0)}`}
                  style={{ width: `${result?.overall_score || 0}%` }}
                />
              </div>
            </div>

            <div className="modules-grid">
              {result?.modules &&
                Object.entries(result.modules).map(([name, data]) => (
                  <ModuleCard key={name} name={name} data={data} />
                ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}