import json
from datetime import date, timedelta

import streamlit as st

import store
from draft import make_draft
from facts import check, extract, news, plan
from hybrid import hybrid_rank, search


def run(name, company, offering, note, override, confirmed):
    data = {"name": name, "company": company, "offering": offering,
            "title": st.session_state.get("title", "").strip()}
    with st.status("Researching...", expanded=True) as box:
        def keep(found):
            unique = {c["url"]: c for c in found}
            return [c for c in unique.values()
                    if company.lower() in c["text"].lower() and "/topic/" not in c["url"]]

        def analyse(chunks):
            top = hybrid_rank(f"{company} {name} {data['title']}: signs they need {offering}",
                              chunks, top_n=12)
            if note.strip():
                top.append({"url": "https://pasted-by-rep/note", "text": note})
            data["searched"] = [c["url"] for c in top]
            if not top:
                return [], [], "unclear"
            research = extract(name, company, offering, top)
            data["competitor_quote"] = research.competitor_quote
            data["person_quote"] = research.person_quote
            return (*check(research, top), research.relationship)

        st.write("1. Planning searches")
        queries = [
            f"{company} expansion OR funding OR acquisition news",
            f"{company} hiring accounts payable finance team",
            f"{name} {company} interview OR podcast OR post",
            f"{company} sells {offering}",
        ] + plan(name, company, data["title"], offering)
        st.write("2. Searching the web")
        chunks = keep(search(queries) + news(company))
        st.write(f"3. Ranking {len(chunks)} pages, then checking facts")
        kept, rejected, relationship = analyse(chunks)

        if not kept and relationship != "competitor":
            st.write("4. No good hook yet, searching once more")
            more = plan(name, company, data["title"], offering, retry=True)
            if more:
                chunks = keep(chunks + search(more))
                kept, rejected, relationship = analyse(chunks)
        data.update(facts=kept, rejected=rejected, relationship=relationship)
        if relationship == "competitor" and not override:
            status = "stopped: competitor"
        elif not data.get("person_quote") and not confirmed:
            status = "stopped: person not confirmed"
        else:
            st.write("Writing and verifying the draft")
            draft, hook, problems = make_draft(data)
            data.update(subject=draft.subject, body=draft.body, why=draft.why,
                        hook=hook, problems=problems)
            status = "pending review"
        box.update(label="Finished", state="complete")

    st.session_state.run_id = store.save(name, company, status, data)


def show(run_id, place="new"):
    status, data = store.get(run_id)
    st.subheader(f"{data['name']} at {data['company']}: {status}")
    if status == "stopped: person not confirmed":
        st.warning("No page shows that this person works at this company. Check the name,"
                   " or confirm it with the box above the button and run again.")
        return
    if "body" not in data:
        st.warning("This company looks like a competitor, so no draft was written.")
        st.caption(f"Evidence: {data.get('competitor_quote', '')}")
        st.caption("If this is wrong, tick the box above the button and run again.")
        return
    if any(f["problem"].startswith("sensitive") for f in data["rejected"]):
        st.warning("Sensitive news was found and not used. Read it before you send.")
    left, right = st.columns([3, 2])
    with left:
        subject = st.text_input("Subject", data["subject"], key=f"s{place}{run_id}")
        body = st.text_area("Email", data["body"], height=240, key=f"b{place}{run_id}")
        if data["problems"]:
            st.warning("Check before approving: " + "; ".join(data["problems"]))
        else:
            st.success("Automatic check passed. Please still read it.")
        ready = not data["problems"] or st.checkbox(
            "I checked the warning against the source", key=f"c{place}{run_id}")
        approve, reject = st.columns(2)
        choice = None
        if approve.button("Approve", type="primary", key=f"a{place}{run_id}",
                          disabled=not ready):
            choice = "approved"
        if reject.button("Reject", key=f"r{place}{run_id}"):
            choice = "rejected"
        if choice:
            data.update(subject=subject, body=body)
            store.update(run_id, choice, data)
            st.rerun()
    with right:
        if data["hook"]:
            st.markdown("**Chosen hook**")
            st.write(data["hook"]["fact"])
            st.caption(f"“{data['hook']['quote']}”")
            st.write(data["hook"]["url"])
            when = data["hook"].get("date")
            st.caption(f"Date: {when or 'unknown'}")
            if not when or when >= str(date.today() - timedelta(days=1)):
                st.warning("The date may be wrong or only a page update. Open the link.")
        else:
            st.info("No strong hook found. This is a general draft.")
        st.write("Why:", data["why"])
    with st.expander(f"Rejected facts ({len(data['rejected'])})"):
        for f in data["rejected"]:
            st.write(f"{f['fact']} → {f['problem']}")
    with st.expander("Pages read"):
        for url in data["searched"]:
            st.write(url)


st.set_page_config(page_title="Prospect Outreach", layout="wide")
st.title("Prospect outreach")
new_tab, history_tab = st.tabs(["New run", "History"])

with new_tab:
    name = st.text_input("Person (who you are emailing)", placeholder="e.g. Shashank Kumar")
    company = st.text_input("Company (where they work)", placeholder="e.g. RazorpayX")
    st.text_input("Job title (optional)", placeholder="e.g. Founder and CEO", key="title")
    offering = st.text_input("What you sell", "invoice processing automation for accounts payable teams")
    note = st.text_area("Optional: paste a post or article text")
    override = st.checkbox("Draft even if flagged as a competitor")
    confirmed = st.checkbox("I have confirmed this person works at this company")
    if st.button("Research and draft", type="primary"):
        if name.strip() and company.strip() and offering.strip():
            st.session_state.pop("run_id", None)
            try:
                run(name.strip(), company.strip(), offering.strip(), note, override, confirmed)
            except Exception as error:
                st.error(f"The run failed: {error}")
        else:
            st.error("Fill in the name, company and offering.")
    if "run_id" in st.session_state:
        show(st.session_state.run_id)

with history_tab:
    rows = store.all_runs()
    if rows:
        total, ok, waiting = st.columns(3)
        total.metric("Runs", len(rows))
        ok.metric("Approved", sum(r["status"] == "approved" for r in rows))
        waiting.metric("Pending review", sum(r["status"] == "pending review" for r in rows))
        st.dataframe(rows, hide_index=True)
        labels = {r["id"]: f"{r['time']} · {r['prospect']} at {r['company']} · {r['status']}"
                  for r in rows}
        picked = st.selectbox("Open a past run", list(labels), index=None,
                              format_func=labels.get)
        if picked:
            show(picked, "history")
    else:
        st.write("No runs yet.")