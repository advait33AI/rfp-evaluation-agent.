"""RFP Evaluation Agent: Streamlit interface.

Upload proposals, choose or build a rubric, and score them. Every score must
cite text that a mechanical check can find in the source document.

The Verify tab works with no API key, because the fastest way to understand what
this system does is to try to fool it.
"""

from __future__ import annotations

import html
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd
import streamlit as st

from core.documents import load_proposal
from core.report import build_memo, build_workbook
from core.rubric import SCALE, weighted_total
from core.rubrics import (blank_rubric_dataframe, dataframe_to_rubric,
                          get_template, rubric_to_dataframe, template_names)
from core.scoring import find_gaps, interview_questions, score_proposal
from core.verify import VERIFY_THRESHOLD, verify_quote

st.set_page_config(page_title="RFP Evaluation Agent", page_icon="\u25a4",
                   layout="wide")

st.html("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Newsreader:opsz,wght@6..72,400;6..72,600&family=Inter+Tight:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&display=swap');
:root {
  --ink:#1A1D21; --paper:#FAFAF8; --navy:#1F3A5F; --sage:#4A7C59;
  --rust:#A63D2F; --ochre:#B08422; --muted:#6E7378; --rule:#E0E2DE;
}
html, body, [class*="css"] { font-family:'Inter Tight',sans-serif; }
h1,h2,h3 { font-family:'Newsreader',serif !important; letter-spacing:-0.01em; }
.title { font-family:'Newsreader',serif; font-size:2.15rem; font-weight:600;
  color:var(--ink); margin:0 0 .1rem 0; line-height:1.1; }
.sub { font-family:'IBM Plex Mono',monospace; font-size:.72rem;
  text-transform:uppercase; letter-spacing:.15em; color:var(--muted);
  margin-bottom:1.3rem; }

/* Verification result: the signature element. Either the text was found in the
   document or it was not, and the answer should look as binary as it is. */
.vr { border:1px solid var(--rule); border-left:4px solid var(--muted);
  padding:.9rem 1.1rem; margin:.6rem 0; background:#F2F4F1; }
.vr.ok { border-left-color:var(--sage); }
.vr.no { border-left-color:var(--rust); }
.vr-verdict { font-family:'IBM Plex Mono',monospace; font-size:.72rem;
  text-transform:uppercase; letter-spacing:.14em; color:var(--muted);
  margin-bottom:.35rem; }
.vr.ok .vr-verdict { color:var(--sage); }
.vr.no .vr-verdict { color:var(--rust); }
.vr-main { font-size:1.02rem; color:var(--ink); font-weight:500; }
.vr-meta { font-family:'IBM Plex Mono',monospace; font-size:.78rem;
  color:var(--muted); margin-top:.35rem; }

.cite { border-left:2px solid var(--rule); padding:.45rem .8rem;
  margin:.35rem 0; background:#F4F5F3; font-size:.87rem; }
.cite.ok { border-left-color:var(--sage); }
.cite.no { border-left-color:var(--rust); background:#FBF0EE; }
.cite-meta { font-family:'IBM Plex Mono',monospace; font-size:.7rem;
  color:var(--muted); margin-top:.25rem; }
.pill { font-family:'IBM Plex Mono',monospace; font-size:.66rem;
  text-transform:uppercase; letter-spacing:.1em; padding:.12rem .45rem;
  color:#fff; background:var(--muted); }
.pill.hi { background:var(--sage); }
.pill.lo { background:var(--rust); }
.pill.mid { background:var(--ochre); }
[data-testid="stMetricValue"] { font-family:'IBM Plex Mono',monospace; }
</style>
""")


def esc(s) -> str:
    return html.escape(str(s))


# ---------------------------------------------------------------- state
def init():
    ss = st.session_state
    ss.setdefault("proposals", {})          # vendor -> Proposal
    ss.setdefault("rubric_df", rubric_to_dataframe(
        get_template("Software / digital platform")))
    ss.setdefault("results", {})            # vendor -> [CriterionScore]
    ss.setdefault("traces", {})
    ss.setdefault("questions", {})
    ss.setdefault("loaded_samples", False)


init()
ss = st.session_state


@st.cache_resource(show_spinner=False)
def _load_cached(path: str, vendor: str):
    return load_proposal(path, vendor)


SAMPLE_SETS = {
    "Software platform (4 vendors)": ("data/proposals",
                                      "Software / digital platform"),
    "Research / M&E (3 vendors)": ("data/proposals_research",
                                   "Research / evaluation (M&E)"),
}


def load_samples(folder_name: str) -> int:
    """Load a bundled set of synthetic proposals."""
    folder = Path(__file__).parent / folder_name
    if not folder.exists():
        return 0
    n = 0
    for pdf in sorted(folder.glob("*.pdf")):
        vendor = pdf.stem.replace("_", " ").title()
        try:
            ss.proposals[vendor] = _load_cached(str(pdf), vendor)
            n += 1
        except Exception as exc:
            st.warning(f"Could not read {pdf.name}: {exc}")
    return n


# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.markdown("### Proposals")
    ups = st.file_uploader("Upload proposal PDFs", type=["pdf"],
                           accept_multiple_files=True)
    if ups:
        for up in ups:
            vendor = Path(up.name).stem.replace("_", " ").title()
            if vendor in ss.proposals:
                continue
            try:
                with tempfile.NamedTemporaryFile(delete=False,
                                                 suffix=".pdf") as tmp:
                    tmp.write(up.getbuffer())
                    tmp_path = tmp.name
                ss.proposals[vendor] = load_proposal(tmp_path, vendor)
                st.success(f"Loaded {vendor}")
            except Exception as exc:
                st.error(f"Could not read {up.name}. {exc}")

    sample_choice = st.selectbox("Sample set", list(SAMPLE_SETS))
    c1, c2 = st.columns(2)
    if c1.button("Load samples", width="stretch"):
        folder, rubric_name = SAMPLE_SETS[sample_choice]
        n = load_samples(folder)
        if n:
            # Load the rubric that matches the sample set, since scoring
            # construction bids against a software rubric is meaningless.
            ss.rubric_df = rubric_to_dataframe(get_template(rubric_name))
            ss.results, ss.traces, ss.questions = {}, {}, {}
            st.success(f"Loaded {n} proposals and the {rubric_name} rubric.")
        else:
            st.warning(f"No PDFs found in {folder}.")
    if c2.button("Clear all", width="stretch"):
        ss.proposals, ss.results, ss.traces, ss.questions = {}, {}, {}, {}
        st.rerun()

    if ss.proposals:
        st.caption(f"{len(ss.proposals)} loaded:")
        for v, p in ss.proposals.items():
            st.caption(f"  {v} ({p.page_count} pages)")

    st.markdown("---")
    st.markdown("### Language model")
    st.caption("Free Groq key from console.groq.com. Needed for scoring, not "
               "for the Verify tab.")

    default_key = ""
    try:
        default_key = st.secrets.get("GROQ_API_KEY", "")
    except Exception:
        pass
    api_key = st.text_input("Groq API key", value=default_key, type="password")

    ask, model = None, None
    if api_key:
        try:
            from core.llm import list_models, make_ask, make_client, pick_model
            client = make_client(api_key)
            if "models" not in ss:
                ss.models = list_models(client)
            model = st.selectbox("Model", ss.models,
                                 index=ss.models.index(pick_model(ss.models)))
            ask = make_ask(client, model)
        except Exception as exc:
            st.error(f"Could not reach Groq. {exc}")
    else:
        st.info("Add a key to enable scoring.")


st.html('<div class="title">RFP Evaluation Agent</div>')
st.html('<div class="sub">Scores proposals against a rubric, and cannot claim '
        'what it cannot cite</div>')

tab_rubric, tab_verify, tab_score, tab_results, tab_export = st.tabs(
    ["Rubric", "Verify", "Score", "Results", "Export"])


# ---------------------------------------------------------------- rubric
with tab_rubric:
    st.markdown("Pick a template for your procurement type, then edit it. The "
                "engine scores whatever criteria you give it, so this works for "
                "any kind of tender.")

    c1, c2 = st.columns([3, 1])
    choice = c1.selectbox("Template", template_names() + ["Build from scratch"])
    if c2.button("Load template", width="stretch"):
        ss.rubric_df = (blank_rubric_dataframe()
                        if choice == "Build from scratch"
                        else rubric_to_dataframe(get_template(choice)))
        ss.results, ss.traces, ss.questions = {}, {}, {}
        st.rerun()

    st.markdown("#### Criteria")
    st.caption("Weights should sum to 1.0. The question is what the agent "
               "actually tries to answer, and the hints seed its first search.")

    edited = st.data_editor(
        ss.rubric_df, num_rows="dynamic", width="stretch", key="rubric_editor",
        column_config={
            "id": st.column_config.TextColumn("ID", width="small"),
            "name": st.column_config.TextColumn("Criterion", width="medium"),
            "category": st.column_config.TextColumn("Category", width="small"),
            "weight": st.column_config.NumberColumn(
                "Weight", format="%.2f", min_value=0.0, max_value=1.0,
                step=0.01),
            "question": st.column_config.TextColumn("Question", width="large"),
            "evidence_hints": st.column_config.TextColumn(
                "Search hints", width="medium"),
        })
    ss.rubric_df = edited

    rubric, problems = dataframe_to_rubric(edited)
    total_w = sum(c.weight for c in rubric)
    m1, m2 = st.columns(2)
    m1.metric("Criteria", len(rubric))
    m2.metric("Weights sum to", f"{total_w:.3f}",
              "correct" if abs(total_w - 1) < 0.005 else "should be 1.000",
              delta_color="normal" if abs(total_w - 1) < 0.005 else "inverse")
    for p in problems:
        st.warning(p)

    with st.expander("Scoring scale"):
        for k, v in SCALE.items():
            st.markdown(f"**{k}** {v}")


rubric, _ = dataframe_to_rubric(ss.rubric_df)


# ---------------------------------------------------------------- verify
with tab_verify:
    st.markdown("#### Try to fool the verifier")
    st.markdown(
        "This is the check that sits behind every score. Paste any text and it "
        "will be located in the document or rejected. Try quoting the proposal "
        "accurately, then try inventing something plausible.")

    if not ss.proposals:
        st.info("Load a proposal first, from the sidebar.")
    else:
        vendor = st.selectbox("Document", list(ss.proposals), key="vsel")
        prop = ss.proposals[vendor]

        sample = ""
        if prop.chunks:
            sample = prop.chunks[min(2, len(prop.chunks) - 1)].text[:180]

        FAKE = ("We guarantee 99.99 percent uptime backed by financial "
                "penalties and will place a full-time engineer on site for "
                "the first six months after go-live.")

        # A text_area given both a key and a value ignores the value on rerun,
        # so the buttons below write to the widget's own state key instead.
        # This runs before the widget is created, which is what makes it work.
        if "vq_area" not in ss:
            ss.vq_area = sample

        c1, c2 = st.columns(2)
        if c1.button("Insert a real quote", width="stretch"):
            ss.vq_area = sample
        if c2.button("Insert an invented quote", width="stretch"):
            ss.vq_area = FAKE

        quote = st.text_area("Text to check", height=110, key="vq_area")

        if quote.strip():
            r = verify_quote(prop, quote)
            cls = "ok" if r.verified else "no"
            verdict = "Found in document" if r.verified else "Not found"
            detail = (f"Page {r.page}" if r.verified
                      else "No matching passage")
            st.html(f"""
            <div class="vr {cls}">
              <div class="vr-verdict">{verdict}</div>
              <div class="vr-main">{esc(detail)}</div>
              <div class="vr-meta">Best similarity {r.score:.1f} against a
                threshold of {VERIFY_THRESHOLD:.0f}</div>
            </div>""")
            st.caption(r.reason)

        with st.expander("Why this is not another model call"):
            st.markdown("""
A language model asked to justify a score will sometimes produce a quote that is
plausible, on topic, and entirely invented. Asking a second model whether the
quote is real just moves the problem.

So this check is mechanical. The text is matched against the source document
directly. Fuzzy rather than exact, because PDF extraction mangles hyphenation
and line breaks and models legitimately normalise whitespace, but the threshold
is calibrated: across 140 test quotes, invented sentences never scored above 53
against a threshold of 88.
""")


# ---------------------------------------------------------------- score
with tab_score:
    if not ss.proposals:
        st.info("Load proposals from the sidebar first.")
    elif not rubric:
        st.info("Set up a rubric first.")
    elif ask is None:
        st.info("Add a Groq API key in the sidebar to run scoring.")
    else:
        st.markdown(f"Scoring **{len(ss.proposals)}** proposals against "
                    f"**{len(rubric)}** criteria.")
        st.caption(f"{len(ss.proposals) * len(rubric)} scoring passes, each of "
                   "which may search twice and score twice. Expect a minute or "
                   "two.")

        gen_q = st.checkbox("Also generate interview questions", value=True)

        if st.button("Run evaluation", type="primary"):
            bar = st.progress(0.0)
            status = st.empty()
            total = len(ss.proposals)
            ss.results, ss.traces, ss.questions = {}, {}, {}

            for i, (vendor, prop) in enumerate(ss.proposals.items()):
                def prog(step, n, name, v=vendor, i=i):
                    frac = (i + step / n) / total
                    bar.progress(min(frac, 1.0))
                    status.caption(f"{v}: {name}")
                try:
                    scores, traces = score_proposal(ask, prop, rubric, prog)
                    ss.results[vendor] = scores
                    ss.traces[vendor] = traces
                    if gen_q:
                        ss.questions[vendor] = interview_questions(
                            ask, vendor, scores, rubric)
                except Exception as exc:
                    st.error(f"Scoring failed for {vendor}. {exc}")

            bar.progress(1.0)
            status.empty()
            st.success("Done. See the Results tab.")


# ---------------------------------------------------------------- results
with tab_results:
    if not ss.results:
        st.info("No results yet. Run an evaluation from the Score tab.")
    else:
        totals = sorted(((weighted_total(ss.results[v], rubric), v)
                         for v in ss.results), reverse=True)

        cols = st.columns(min(len(totals), 4))
        for i, (total, vendor) in enumerate(totals[:4]):
            gaps_n = sum(1 for s in ss.results[vendor] if s.is_gap)
            cols[i].metric(vendor, f"{total:.1f}%",
                           f"{gaps_n} gaps" if gaps_n else "no gaps",
                           delta_color="inverse" if gaps_n else "normal")

        st.markdown("#### Scoring matrix")
        by_vendor = {v: {s.criterion_id: s for s in ss.results[v]}
                     for v in ss.results}
        matrix = pd.DataFrame(
            [{"Criterion": f"{c.id} {c.name}", "Weight": c.weight,
              **{v: (by_vendor[v].get(c.id).score
                     if by_vendor[v].get(c.id) else None) for v in ss.results}}
             for c in rubric])
        st.dataframe(matrix, width="stretch", hide_index=True,
                     column_config={
                         "Weight": st.column_config.NumberColumn(format="%.2f"),
                         **{v: st.column_config.NumberColumn(format="%d")
                            for v in ss.results}})

        st.markdown("#### Evidence")
        vendor = st.selectbox("Vendor", list(ss.results), key="rsel")
        by_id = {c.id: c for c in rubric}

        # Reliability counters: the numbers an interviewer will ask about.
        all_cites = [c for s in ss.results[vendor] for c in s.citations]
        rescored = sum(1 for t in ss.traces.get(vendor, [])
                       if t.needed_rescore)
        requeried = sum(1 for t in ss.traces.get(vendor, [])
                        if t.needed_requery)
        k1, k2, k3 = st.columns(3)
        k1.metric("Citations", len(all_cites))
        k2.metric("Unverified", sum(1 for c in all_cites if not c.verified))
        k3.metric("Re-scored / re-queried", f"{rescored} / {requeried}")

        for s in ss.results[vendor]:
            crit = by_id.get(s.criterion_id)
            if crit is None:
                continue
            cls = "hi" if s.score >= 4 else ("lo" if s.score <= 1 else "mid")
            with st.expander(
                    f"{s.criterion_id}  {crit.name}   score {s.score}/5"):
                st.html(f'<span class="pill {cls}">{s.score} of 5</span>')
                st.markdown(s.rationale or "(no rationale)")
                if s.citations:
                    for c in s.citations:
                        ok = "ok" if c.verified else "no"
                        meta = (f"verified on page {c.verified_page}, "
                                f"match {c.match_score:.0f}" if c.verified
                                else f"NOT FOUND, best match "
                                     f"{c.match_score:.0f}")
                        st.html(f"""
                        <div class="cite {ok}">{esc(c.quote)}
                          <div class="cite-meta">{meta}</div></div>""")
                else:
                    st.caption("No citation. Scored as not addressed.")
                if s.rejected_reasons:
                    st.caption("Rejected on an earlier attempt: "
                               + "; ".join(s.rejected_reasons)[:300])

        st.markdown("#### Gaps")
        gaps = find_gaps(ss.results[vendor], rubric)
        if not gaps:
            st.success("This vendor addressed every criterion.")
        for g in gaps:
            st.markdown(f"- **{g['name']}** (weight {g['weight']:.0%}, scored "
                        f"{g['score']}/5)")

        if ss.questions.get(vendor):
            st.markdown("#### Interview questions")
            for q in ss.questions[vendor]:
                st.markdown(f"**{q.get('question','')}**")
                if q.get("why"):
                    st.caption(f"Looking for: {q['why']}")


# ---------------------------------------------------------------- export
with tab_export:
    if not ss.results:
        st.info("Run an evaluation first.")
    else:
        st.markdown("The workbook carries the full audit trail: every citation, "
                    "the page it was found on, and every score that was "
                    "rejected and re-done.")
        c1, c2 = st.columns(2)
        c1.download_button(
            "Download scoring workbook",
            data=build_workbook(rubric, ss.results, ss.traces),
            file_name="proposal_evaluation.xlsx",
            mime=("application/vnd.openxmlformats-officedocument"
                  ".spreadsheetml.sheet"),
            type="primary", width="stretch")

        gaps = {v: find_gaps(ss.results[v], rubric) for v in ss.results}
        c2.download_button(
            "Download evaluation memo",
            data=build_memo(rubric, ss.results, gaps, ss.questions),
            file_name="evaluation_memo.docx",
            mime=("application/vnd.openxmlformats-officedocument"
                  ".wordprocessingml.document"), width="stretch")
