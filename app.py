"""
JD Parser - Step 1 of MindMap Recruitment Agent
Extracts structured requirements from Job Descriptions (PDF, DOCX, TXT)

Usage:
    python app.py path/to/jd.pdf
    python app.py path/to/jd.pdf --provider anthropic --api-key YOUR_KEY
    python app.py --text "We are hiring a DevOps Engineer..."
    python app.py path/to/jd.pdf --output result.json
"""

import os
import sys
import json
import re
import argparse
import requests
from io import BytesIO

# --- Config ---
# Set your API key via environment variable: export OPENAI_API_KEY=sk-...
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")


# --- File parsers ---
def extract_text_from_pdf(content: bytes) -> str:
    from PyPDF2 import PdfReader
    reader = PdfReader(BytesIO(content))
    text = ""
    for page in reader.pages:
        page_text = page.extract_text()
        if page_text:
            text += page_text + "\n"
    return text.strip()


def extract_text_from_docx(content: bytes) -> str:
    from docx import Document
    doc = Document(BytesIO(content))
    return "\n".join([p.text for p in doc.paragraphs if p.text.strip()]).strip()


def extract_text_from_file(filename: str, content: bytes) -> str:
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if ext == "pdf":
        return extract_text_from_pdf(content)
    elif ext in ("docx", "doc"):
        return extract_text_from_docx(content)
    else:
        return content.decode("utf-8", errors="replace")


# --- LLM Extraction ---
EXTRACTION_PROMPT = """You are a JD (Job Description) parser AND an expert Indian IT recruiter who uses Naukri Resdex daily.

Extract structured information from the given job description.

Return ONLY valid JSON with exactly these fields (no markdown, no backticks, no explanation):

{
  "job_title": "exact title from JD",
  "job_title_variations": ["alternate titles a candidate might use on their resume, e.g. for 'GCP DevOps Engineer' include 'Cloud DevOps Engineer', 'DevOps Engineer', 'SRE Engineer', 'Platform Engineer'"],
  "company": "company name if mentioned, else null",
  "client": "client/project name if this is a vendor/consultancy role, else null",
  "location": ["list of locations mentioned"],
  "work_mode": "remote / hybrid / onsite / not specified",
  "experience_min": 0,
  "experience_max": 0,
  "experience_unit": "years",
  "must_have_skills": ["list of mandatory/required skills - each skill as a short phrase"],
  "nice_to_have_skills": ["list of preferred/good-to-have skills"],
  "education": ["list of education requirements"],
  "certifications": ["any certifications mentioned"],
  "responsibilities": ["top 5 key responsibilities, keep each short"],
  "domain": "industry/domain if mentioned (e.g., fintech, healthcare, ecommerce)",
  "employment_type": "full-time / part-time / contract / not specified",
  "salary_range": "salary info if mentioned, else null",

  "resdex_form": {
    "any_keywords": "Comma-separated keywords for the ANY KEYWORD box. Resdex returns resumes matching AT LEAST ONE of these. Put role title variations and alternate designations here. Example: GCP DevOps Engineer, Cloud DevOps Engineer, SRE Engineer, Platform Engineer, DevOps Lead",
    "all_keywords": "Comma-separated keywords for the ALL KEYWORD box. Resdex returns resumes matching ALL of these. Put EXACTLY 3 most critical must-have skills here. No more than 3. Example: GCP, Terraform, Kubernetes",
    "exclude_keywords": "Comma-separated keywords for the EXCLUDE KEYWORD box. Resdex removes resumes with ANY of these. Use to filter out irrelevant profiles. Example: Fresher, Intern, AWS (if role is strictly GCP)",
    "experience_min": 0,
    "experience_max": 0,
    "locations": ["cities for the Location dropdown"],
    "industry": "Naukri industry category e.g. IT-Software / Software Services",
    "functional_area": "Naukri functional area e.g. IT Software - Application Programming",
    "candidate_active_in": "recommended freshness filter e.g. 1 month, 3 months, 6 months"
  },

  "screening_questions": ["3-5 quick yes/no or short-answer questions a recruiter can ask candidates on a screening call to verify fit"]
}

IMPORTANT RULES:

1. If something is not mentioned in the JD, use null for strings, empty array [] for lists, 0 for numbers.
2. For experience, extract the numeric range. If JD says "5+ years", set min=5, max=0 (open upper bound).
3. Separate must-have vs nice-to-have carefully. If JD doesn't differentiate, put all in must_have_skills.

4. NAUKRI RESDEX FORM RULES (this is the most important output — the recruiter will directly copy these into Resdex):

   Resdex Advanced Search has 3 keyword boxes:
   - ANY KEYWORDS = match at least one (use for role titles and variations)
   - ALL KEYWORDS = must match all (use for core must-have skills ONLY)
   - EXCLUDE KEYWORDS = remove matches (use to filter noise)

   Rules for ANY KEYWORDS box:
   - Put the job title + all reasonable variations a candidate might use as their designation
   - Think about what Indian IT professionals actually put as their title on Naukri
   - Include short forms and long forms: "DevOps Engineer", "DevOps Lead", "SRE", "Site Reliability Engineer"
   - Comma-separated, no boolean operators needed (Resdex handles the OR automatically)

   Rules for ALL KEYWORDS box:
   - STRICTLY only 3 keywords. No more. Pick the 3 most critical differentiating skills that a candidate absolutely MUST have. Everything else can be verified on a screening call.
   - Too many keywords here = zero results. 3 is the sweet spot.
   - Use short skill names as candidates write them: "GCP" not "Google Cloud Platform", "K8s" or "Kubernetes" not "container orchestration"
   - Comma-separated, no boolean operators needed (Resdex handles the AND automatically)
   - Do NOT put experience, location, or job titles here

   Rules for EXCLUDE KEYWORDS box:
   - Add terms that would bring irrelevant results: "Fresher", "Intern", "Trainee"
   - If the role is cloud-specific (e.g., GCP only), exclude competing clouds: "AWS", "Azure"
   - If the role is NOT a certain domain, exclude it
   - Can be empty if nothing obvious to exclude

   Experience, location, industry, functional area are SEPARATE DROPDOWN FILTERS — never put these in keyword boxes.

5. Screening questions should help a recruiter quickly verify if the candidate actually has the core skills vs just having keywords on their resume.

6. Keep the total character count of any_keywords + all_keywords under 500 characters (Naukri's limit).

Return ONLY the JSON object. No other text."""


def parse_jd_with_llm(jd_text: str, api_key: str, provider: str = "openai") -> dict:
    """Send JD text to LLM and get structured extraction."""

    if provider == "openai":
        url = "https://api.openai.com/v1/chat/completions"
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        payload = {
            "model": "gpt-4o",
            "messages": [
                {"role": "system", "content": EXTRACTION_PROMPT},
                {"role": "user", "content": f"Parse this JD:\n\n{jd_text[:8000]}"},
            ],
            "temperature": 0.1,
            "max_tokens": 2000,
        }
    elif provider == "anthropic":
        url = "https://api.anthropic.com/v1/messages"
        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        payload = {
            "model": "claude-sonnet-4-20250514",
            "max_tokens": 2000,
            "system": EXTRACTION_PROMPT,
            "messages": [
                {"role": "user", "content": f"Parse this JD:\n\n{jd_text[:8000]}"},
            ],
        }
    else:
        raise ValueError(f"Unsupported provider: {provider}")

    resp = requests.post(url, headers=headers, json=payload, timeout=60)

    if resp.status_code != 200:
        raise RuntimeError(f"LLM API error: {resp.status_code} - {resp.text[:500]}")

    data = resp.json()

    if provider == "openai":
        raw_text = data["choices"][0]["message"]["content"]
    else:
        raw_text = data["content"][0]["text"]

    raw_text = raw_text.strip()
    raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text)
    raw_text = re.sub(r"\s*```$", "", raw_text)

    try:
        return json.loads(raw_text)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"Failed to parse LLM response as JSON: {e}\n\nRaw: {raw_text[:500]}")


def print_results(parsed: dict):
    """Pretty-print the parsed JD results to terminal."""
    print("\n" + "=" * 60)
    print(f"  {parsed.get('job_title', 'Unknown Role')}")
    print("=" * 60)

    print(f"\nCompany   : {parsed.get('company') or 'N/A'}")
    print(f"Location  : {', '.join(parsed.get('location', [])) or 'N/A'}")
    print(f"Work Mode : {parsed.get('work_mode', 'N/A')}")
    print(f"Experience: {parsed.get('experience_min', 0)}–{parsed.get('experience_max', 0)} {parsed.get('experience_unit', 'years')}")

    print("\n--- Must-Have Skills ---")
    for s in parsed.get("must_have_skills", []):
        print(f"  • {s}")

    print("\n--- Nice-to-Have Skills ---")
    for s in parsed.get("nice_to_have_skills", []):
        print(f"  • {s}")

    resdex = parsed.get("resdex_form", {})
    if resdex:
        print("\n" + "=" * 60)
        print("  NAUKRI RESDEX — Copy Into Search Form")
        print("=" * 60)
        print(f"\nANY Keywords  : {resdex.get('any_keywords', '')}")
        print(f"ALL Keywords  : {resdex.get('all_keywords', '')}")
        print(f"EXCLUDE       : {resdex.get('exclude_keywords', '')}")
        print(f"Experience    : {resdex.get('experience_min', 0)}–{resdex.get('experience_max', 0)} years")
        print(f"Locations     : {', '.join(resdex.get('locations', []))}")
        print(f"Industry      : {resdex.get('industry', '')}")
        print(f"Functional    : {resdex.get('functional_area', '')}")
        print(f"Active In     : {resdex.get('candidate_active_in', '')}")

    print("\n--- Screening Questions ---")
    for i, q in enumerate(parsed.get("screening_questions", []), 1):
        print(f"  {i}. {q}")

    print()


def main():
    parser = argparse.ArgumentParser(description="Parse a Job Description and get Naukri Resdex search suggestions.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("file", nargs="?", help="Path to JD file (PDF, DOCX, TXT)")
    group.add_argument("--text", help="JD as plain text string")
    parser.add_argument("--provider", default="openai", choices=["openai", "anthropic"], help="LLM provider (default: openai)")
    parser.add_argument("--api-key", default="", help="API key (uses hardcoded key if not provided)")
    parser.add_argument("--output", help="Save full JSON output to this file path")

    args = parser.parse_args()

    api_key = args.api_key or OPENAI_API_KEY

    # Get JD text
    if args.text:
        jd_text = args.text
    else:
        if not os.path.exists(args.file):
            print(f"Error: File not found: {args.file}")
            sys.exit(1)
        with open(args.file, "rb") as f:
            content = f.read()
        jd_text = extract_text_from_file(args.file, content)

    if len(jd_text.strip()) < 50:
        print("Error: Could not extract enough text from the file. Please check the file format.")
        sys.exit(1)

    print(f"Parsing JD with {args.provider}...")

    try:
        parsed = parse_jd_with_llm(jd_text, api_key, args.provider)
    except RuntimeError as e:
        print(f"Error: {e}")
        sys.exit(1)

    print_results(parsed)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump({"jd_text": jd_text, "parsed": parsed}, f, indent=2, ensure_ascii=False)
        print(f"Full JSON saved to: {args.output}")


if __name__ == "__main__":
    main()
