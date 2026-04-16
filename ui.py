"""
JD Parser UI - Streamlit Frontend
Upload a JD → See extracted requirements → Get Naukri search suggestions
"""

import streamlit as st
import requests
import json

# --- Page Config ---
st.set_page_config(
    page_title="JD Parser | MindMap Recruitment Agent",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded",
)

# --- Custom CSS ---
st.markdown("""
<style>
    .main { padding-top: 1rem; }
    .stTabs [data-baseweb="tab-list"] { gap: 8px; }
    .stTabs [data-baseweb="tab"] {
        padding: 8px 20px;
        border-radius: 8px;
    }
    div[data-testid="stMetric"] {
        background: #f8f9fa;
        border: 1px solid #e9ecef;
        border-radius: 8px;
        padding: 12px 16px;
    }
    .skill-tag {
        display: inline-block;
        background: #e8f4f8;
        border: 1px solid #b8dae6;
        border-radius: 16px;
        padding: 4px 12px;
        margin: 3px;
        font-size: 0.85em;
        color: #1a5276;
    }
    .nice-tag {
        display: inline-block;
        background: #fef9e7;
        border: 1px solid #f9e79f;
        border-radius: 16px;
        padding: 4px 12px;
        margin: 3px;
        font-size: 0.85em;
        color: #7d6608;
    }
    .search-box {
        background: #eaf2f8;
        border-left: 4px solid #2e86c1;
        border-radius: 4px;
        padding: 16px;
        margin: 8px 0;
        font-family: monospace;
        font-size: 0.95em;
    }
    .section-header {
        color: #1b4f72;
        border-bottom: 2px solid #2e86c1;
        padding-bottom: 4px;
        margin-top: 16px;
    }
</style>
""", unsafe_allow_html=True)

# --- Sidebar ---
with st.sidebar:
    st.title("⚙️ Settings")

    api_url = st.text_input(
        "Backend URL",
        value="http://localhost:8000",
        help="URL where jd_parser FastAPI is running",
    )

    st.divider()
    st.caption("MindMap Recruitment Agent v0.1")
    st.caption("Step 1: JD Parsing & Search Generation")

provider = "openai"
api_key = "configured"

# --- Main ---
st.title("🎯 JD Parser")
st.caption("Upload a Job Description → Get structured requirements + Naukri search suggestions")

# --- Input Tabs ---
tab_file, tab_text = st.tabs(["📄 Upload File", "✍️ Paste Text"])

jd_text = None
uploaded_file = None

with tab_file:
    uploaded_file = st.file_uploader(
        "Upload JD (PDF, DOCX, or TXT)",
        type=["pdf", "docx", "doc", "txt"],
        help="Drag and drop or browse for the JD file",
    )

with tab_text:
    jd_text_input = st.text_area(
        "Paste JD text here",
        height=300,
        placeholder="Paste the full job description here...",
    )

# --- Parse Button ---
parse_clicked = st.button("🔍 Parse JD", type="primary", use_container_width=True)

if parse_clicked:
    if not uploaded_file and not jd_text_input:
        st.error("Please upload a file or paste JD text first.")
        st.stop()

    with st.spinner("Parsing JD with AI... This takes 5-10 seconds."):
        try:
            if uploaded_file:
                resp = requests.post(
                    f"{api_url}/parse",
                    files={"file": (uploaded_file.name, uploaded_file.getvalue(), uploaded_file.type)},
                    data={"api_key": "", "provider": provider},
                    timeout=90,
                )
            else:
                resp = requests.post(
                    f"{api_url}/parse-text",
                    data={"jd_text": jd_text_input, "api_key": "", "provider": provider},
                    timeout=90,
                )

            if resp.status_code != 200:
                st.error(f"Error from backend: {resp.status_code} - {resp.text[:300]}")
                st.stop()

            result = resp.json()

            if not result.get("success"):
                st.error(f"Parsing failed: {result.get('error', 'Unknown error')}")
                st.stop()

            st.session_state["parsed"] = result["parsed"]
            st.session_state["jd_text"] = result["jd_text"]

        except requests.exceptions.ConnectionError:
            st.error(f"Cannot connect to backend at {api_url}. Make sure FastAPI server is running.")
            st.stop()
        except Exception as e:
            st.error(f"Error: {str(e)}")
            st.stop()

# --- Display Results ---
if "parsed" in st.session_state:
    p = st.session_state["parsed"]

    st.success("✅ JD parsed successfully!")
    st.divider()

    # --- Overview Row ---
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Job Title", p.get("job_title", "N/A"))
    with col2:
        exp_min = p.get("experience_min", 0)
        exp_max = p.get("experience_max", 0)
        if exp_max:
            st.metric("Experience", f"{exp_min}-{exp_max} years")
        elif exp_min:
            st.metric("Experience", f"{exp_min}+ years")
        else:
            st.metric("Experience", "Not specified")
    with col3:
        locations = p.get("location", [])
        st.metric("Location", ", ".join(locations) if locations else "Not specified")
    with col4:
        st.metric("Work Mode", p.get("work_mode", "Not specified"))

    st.divider()

    # --- Two Column Layout ---
    left, right = st.columns([3, 2])

    with left:
        # Must-have skills
        st.markdown('<h4 class="section-header">🔴 Must-Have Skills</h4>', unsafe_allow_html=True)
        must_have = p.get("must_have_skills", [])
        if must_have:
            tags_html = "".join([f'<span class="skill-tag">{s}</span>' for s in must_have])
            st.markdown(tags_html, unsafe_allow_html=True)
        else:
            st.caption("None extracted")

        # Nice-to-have skills
        st.markdown('<h4 class="section-header">🟡 Nice-to-Have Skills</h4>', unsafe_allow_html=True)
        nice = p.get("nice_to_have_skills", [])
        if nice:
            tags_html = "".join([f'<span class="nice-tag">{s}</span>' for s in nice])
            st.markdown(tags_html, unsafe_allow_html=True)
        else:
            st.caption("None extracted")

        # Responsibilities
        st.markdown('<h4 class="section-header">📋 Key Responsibilities</h4>', unsafe_allow_html=True)
        responsibilities = p.get("responsibilities", [])
        if responsibilities:
            for r in responsibilities:
                st.markdown(f"- {r}")
        else:
            st.caption("None extracted")

    with right:
        # Education & Certs
        st.markdown('<h4 class="section-header">🎓 Education</h4>', unsafe_allow_html=True)
        edu = p.get("education", [])
        if edu:
            for e in edu:
                st.markdown(f"- {e}")
        else:
            st.caption("Not specified")

        certs = p.get("certifications", [])
        if certs:
            st.markdown('<h4 class="section-header">📜 Certifications</h4>', unsafe_allow_html=True)
            for c in certs:
                st.markdown(f"- {c}")

        # Other Info
        st.markdown('<h4 class="section-header">ℹ️ Other Details</h4>', unsafe_allow_html=True)

        company = p.get("company")
        if company:
            st.markdown(f"**Company:** {company}")

        domain = p.get("domain")
        if domain:
            st.markdown(f"**Domain:** {domain}")

        emp_type = p.get("employment_type")
        if emp_type and emp_type != "not specified":
            st.markdown(f"**Type:** {emp_type}")

        salary = p.get("salary_range")
        if salary:
            st.markdown(f"**Salary:** {salary}")

    st.divider()

    # --- NAUKRI RESDEX SECTION ---
    st.markdown("## 🔎 Naukri Resdex — Copy Into Search Form")

    resdex = p.get("resdex_form", {})

    if resdex:
        st.markdown("#### 📝 Keyword Boxes")
        st.caption("Copy each value into the matching Resdex field")

        any_kw = resdex.get("any_keywords", "")
        if any_kw:
            st.markdown('**Any Keywords** — *matches at least ONE (role titles go here)*')
            st.code(any_kw, language=None)

        all_kw = resdex.get("all_keywords", "")
        if all_kw:
            st.markdown('**All Keywords** — *must match ALL (core skills go here)*')
            st.code(all_kw, language=None)

        exc_kw = resdex.get("exclude_keywords", "")
        if exc_kw:
            st.markdown('**Exclude Keywords** — *removes these from results*')
            st.code(exc_kw, language=None)

        st.markdown("")
        st.markdown("#### ⚙️ Dropdown Filters")

        fc1, fc2 = st.columns(2)
        with fc1:
            f_exp_min = resdex.get("experience_min", 0)
            f_exp_max = resdex.get("experience_max", 0)
            if f_exp_min or f_exp_max:
                st.markdown(f"**Experience:** {f_exp_min} - {f_exp_max if f_exp_max else 'any'} years")
            f_locations = resdex.get("locations", [])
            if f_locations:
                st.markdown(f"**Location:** {', '.join(f_locations)}")
            active = resdex.get("candidate_active_in", "")
            if active:
                st.markdown(f"**Active In:** {active}")
        with fc2:
            f_industry = resdex.get("industry", "")
            if f_industry:
                st.markdown(f"**Industry:** {f_industry}")
            f_func = resdex.get("functional_area", "")
            if f_func:
                st.markdown(f"**Functional Area:** {f_func}")
    else:
        # Fallback for older formats
        st.markdown("#### ⚙️ Filters")
        fc1, fc2 = st.columns(2)
        with fc1:
            exp_min = p.get("experience_min", 0)
            exp_max = p.get("experience_max", 0)
            if exp_min or exp_max:
                st.markdown(f"**Experience:** {exp_min} - {exp_max if exp_max else 'any'} years")
            locations = p.get("location", [])
            if locations:
                st.markdown(f"**Location:** {', '.join(locations)}")
        with fc2:
            st.markdown(f"**Work Mode:** {p.get('work_mode', 'Not specified')}")

        for key in ["naukri_resdex_search", "naukri_search_string"]:
            val = p.get(key, "")
            if val:
                st.markdown("#### 🔍 Search String")
                st.code(val, language=None)
                break

    # Title variations
    title_vars = p.get("job_title_variations", [])
    if title_vars:
        st.markdown("#### 🏷️ Title Variations")
        tags_html = "".join([f'<span class="nice-tag">{t}</span>' for t in title_vars])
        st.markdown(tags_html, unsafe_allow_html=True)

    st.divider()

    # --- SCREENING QUESTIONS ---
    questions = p.get("screening_questions", [])
    if questions:
        st.markdown("## 📞 Screening Questions")
        st.caption("Ask on a call to verify real skills")
        for i, q in enumerate(questions, 1):
            st.markdown(f"{i}. {q}")

    st.divider()

    # --- Export ---
    col_a, col_b = st.columns(2)
    with col_a:
        st.download_button(
            "📥 Download Parsed JD (JSON)",
            data=json.dumps(p, indent=2, ensure_ascii=False),
            file_name="parsed_jd.json",
            mime="application/json",
            use_container_width=True,
        )
    with col_b:
        summary_lines = [
            f"Job Title: {p.get('job_title', 'N/A')}",
            f"Company: {p.get('company', 'N/A')}",
            f"Location: {', '.join(p.get('location', []))}",
            f"Experience: {p.get('experience_min', 0)}+ years",
            "",
            "=== RESDEX SEARCH FORM ===",
        ]
        if resdex:
            summary_lines.append(f"Any Keywords: {resdex.get('any_keywords', '')}")
            summary_lines.append(f"All Keywords: {resdex.get('all_keywords', '')}")
            summary_lines.append(f"Exclude: {resdex.get('exclude_keywords', '')}")
        summary_lines.extend([
            "",
            "Must-Have Skills:",
            *[f"  - {s}" for s in p.get("must_have_skills", [])],
            "",
            "Screening Questions:",
            *[f"  {i+1}. {q}" for i, q in enumerate(p.get("screening_questions", []))],
        ])
        st.download_button(
            "📥 Download Summary (TXT)",
            data="\n".join(summary_lines),
            file_name="jd_resdex_guide.txt",
            mime="text/plain",
            use_container_width=True,
        )

    with st.expander("📄 View Original JD Text"):
        st.text(st.session_state.get("jd_text", ""))

    with st.expander("🔧 View Raw JSON"):
        st.json(p)
