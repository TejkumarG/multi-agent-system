"""
Streamlit UI for Multi-Agent System.
Run: streamlit run ui.py
"""
import os
import streamlit as st
import httpx
import json

# Use environment variable for Docker, fallback to localhost for local dev
API_URL = os.getenv("API_URL", "http://localhost:8000") + "/api/v1"

st.set_page_config(page_title="Multi-Agent System", layout="wide")
st.title("Multi-Agent System")

# Sidebar
st.sidebar.header("Navigation")
page = st.sidebar.radio("Go to", ["Submit Goal", "Goals History", "Ingest Documents", "Search"])


def api_call(method: str, endpoint: str, data: dict = None):
    """Make API call to FastAPI backend."""
    try:
        with httpx.Client(timeout=60.0) as client:
            if method == "GET":
                r = client.get(f"{API_URL}{endpoint}")
            elif method == "POST":
                r = client.post(f"{API_URL}{endpoint}", json=data)
            return r.json()
    except Exception as e:
        return {"error": str(e)}


# Page: Submit Goal
if page == "Submit Goal":
    st.header("Submit a Goal")

    # Auto-refresh every 3 seconds to check for approvals
    import time

    # Check for pending approvals (risky actions)
    approvals = api_call("GET", "/hitl/pending")
    if isinstance(approvals, list) and len(approvals) > 0:
        for item in approvals:
            with st.container(border=True):
                st.error(f"**APPROVAL REQUIRED** - Risk: {item['risk_score']:.0%}")
                st.write(f"**Task:** {item['task_id']}")
                st.write(f"**Action:** {item['action']}")
                col1, col2 = st.columns(2)
                with col1:
                    if st.button("Approve", key=f"approve_{item['task_id']}", type="primary"):
                        result = api_call("POST", f"/hitl/{item['task_id']}/approve", {"approved": True})
                        if result.get("status") == "executed":
                            st.success(f"Executed: {result.get('result', 'Done')}")
                        st.rerun()
                with col2:
                    if st.button("Deny", key=f"deny_{item['task_id']}"):
                        api_call("POST", f"/hitl/{item['task_id']}/approve", {"approved": False})
                        st.rerun()
        st.divider()
    elif "current_goal" in st.session_state:
        # Auto-refresh while waiting for approval
        goal_detail = api_call("GET", f"/goals/{st.session_state.current_goal}")
        if goal_detail and goal_detail.get("status") == "awaiting_approval":
            time.sleep(2)
            st.rerun()

    # Check for pending human inputs
    inputs = api_call("GET", "/hitl/inputs")
    if isinstance(inputs, list) and len(inputs) > 0:
        for inp in inputs:
            with st.container(border=True):
                st.warning(f"🤚 **Input Required**")
                st.write(f"**Question:** {inp['question']}")

                if inp.get('options') and len(inp['options']) > 0:
                    response = st.radio("Select:", inp['options'], key=f"opt_{inp['task_id']}")
                else:
                    response = st.text_input("Your response:", key=f"txt_{inp['task_id']}")

                if st.button("Submit", key=f"btn_{inp['task_id']}", type="primary"):
                    api_call("POST", f"/hitl/{inp['task_id']}/input", {"response": response})
                    st.rerun()
        st.divider()

    goal_desc = st.text_area("Goal Description", placeholder="e.g., What is the onboarding process?")

    col1, col2 = st.columns([3, 1])
    with col1:
        submit = st.button("Submit Goal", type="primary")
    with col2:
        if st.button("🔄 Refresh"):
            st.rerun()

    # Show current goal progress if exists
    if "current_goal" in st.session_state:
        goal_id = st.session_state.current_goal
        detail = api_call("GET", f"/goals/{goal_id}")

        if detail and "error" not in detail:
            status = detail.get("status", "processing")
            status_icon = {"completed": "✅", "failed": "❌", "processing": "⏳", "awaiting_approval": "🔒"}.get(status, "⏳")

            st.subheader(f"{status_icon} {goal_id}")
            st.caption(f"Status: **{status}**")

            # Show answer if completed
            if detail.get("result") and detail["result"].get("answer"):
                st.success(detail["result"]["answer"])

            # Show tasks/steps with real-time updates
            if detail.get("tasks"):
                st.write("**Tasks:**")
                for i, task in enumerate(detail["tasks"], 1):
                    task_status = task.get("status", "pending")
                    icon = {"completed": "✅", "in_progress": "⏳", "pending": "⬜", "failed": "❌", "awaiting_approval": "🔒"}.get(task_status, "⬜")

                    with st.container():
                        st.write(f"{i}. {icon} **{task.get('action')}** - _{task_status}_")

                        # Show result if available
                        if task.get("result") and isinstance(task["result"], dict):
                            result_text = task["result"].get("result", "")
                            if result_text:
                                st.info(f"→ {str(result_text)[:200]}")

            # Auto-refresh if still processing or awaiting approval
            if status in ["processing", "in_progress"]:
                time.sleep(1)
                st.rerun()
            elif status == "completed":
                del st.session_state.current_goal

        st.divider()

    if submit:
        if goal_desc:
            result = api_call("POST", "/goals", {"description": goal_desc})
            if "error" in result:
                st.error(f"Error: {result['error']}")
            else:
                st.session_state.current_goal = result.get("goal_id")
                st.rerun()
        else:
            st.warning("Please enter a goal description")




# Page: Goals History
elif page == "Goals History":
    st.header("Goals History")

    if st.button("Refresh"):
        st.rerun()

    goals = api_call("GET", "/goals")

    if isinstance(goals, list) and len(goals) > 0:
        for g in goals:
            status_color = {"completed": "green", "failed": "red", "processing": "orange"}.get(g.get('status', ''), "gray")
            with st.expander(f"**{g.get('goal_id', '')}** - :{status_color}[{g.get('status', '')}] - {g.get('description', '')}", expanded=False):
                st.caption(f"Created: {g.get('created_at', '')}")

                # Get full details
                detail = api_call("GET", f"/goals/{g['goal_id']}")

                if detail and "error" not in detail:
                    # Show answer
                    if detail.get("result") and detail["result"].get("answer"):
                        st.success(f"**Answer:** {detail['result']['answer']}")

                    # Show steps
                    if detail.get("tasks"):
                        st.write("**Steps:**")
                        for i, task in enumerate(detail["tasks"], 1):
                            task_status = "✅" if task.get("status") == "completed" else "❌" if task.get("status") == "failed" else "⏳"
                            st.write(f"{i}. {task_status} **{task.get('action', '')}**")
                            if task.get("result"):
                                result = task["result"]
                                if isinstance(result, dict) and result.get("result"):
                                    st.caption(f"   → {str(result['result'])[:200]}")

                    # Show result steps if available
                    elif detail.get("result") and detail["result"].get("steps"):
                        st.write("**Steps:**")
                        for i, step in enumerate(detail["result"]["steps"], 1):
                            step_icon = "✅" if step.get("status") == "success" else "❌"
                            st.write(f"{i}. {step_icon} **{step.get('action', '')}**")
                            if step.get("summary"):
                                st.caption(f"   → {step['summary']}")
    else:
        st.info("No goals submitted yet")


# Page: Ingest Documents
elif page == "Ingest Documents":
    st.header("Ingest Documents")

    doc_text = st.text_area("Document Text", height=200, placeholder="Paste document content here...")
    doc_id = st.text_input("Document ID (optional)")
    extract_entities = st.checkbox("Extract entities for GraphRAG", value=True)

    if st.button("Ingest", type="primary"):
        if doc_text:
            doc = {"text": doc_text}
            if doc_id:
                doc["id"] = doc_id

            with st.spinner("Chunking and ingesting..."):
                result = api_call("POST", "/ingest", {
                    "documents": [doc],
                    "extract_entities": extract_entities
                })

            if "error" in result:
                st.error(f"Error: {result['error']}")
            else:
                st.success(f"Ingested! {result.get('chunks', 0)} chunks created")
                st.json(result)
        else:
            st.warning("Please enter document text")


# Page: Search
elif page == "Search":
    st.header("Search (Hybrid RAG)")

    col_input, col_btn = st.columns([4, 1])
    with col_input:
        query = st.text_input("Search Query", label_visibility="collapsed", placeholder="Enter search query...")
    with col_btn:
        search_clicked = st.button("Search", type="primary", use_container_width=True)

    if search_clicked and query:
        with st.spinner("Searching..."):
            result = api_call("POST", f"/search?query={query}&top_k=5", {})

        if "error" in result:
            st.error(f"Error: {result['error']}")
        else:
            # Confidence score
            conf = result.get('confidence', 0)
            st.progress(min(conf, 1.0), text=f"Confidence: {conf:.1%}")

            # Tabs for different result types
            tab1, tab2, tab3 = st.tabs(["Vector (Semantic)", "Keyword (BM25)", "Graph (Entities)"])

            with tab1:
                vec_results = result.get('vector_results', [])
                if vec_results:
                    data = []
                    for r in vec_results:
                        data.append({
                            "Score": f"{r.get('score', 0):.3f}",
                            "Text": r.get('text', '')[:150] + "..." if len(r.get('text', '')) > 150 else r.get('text', '')
                        })
                    st.dataframe(data, use_container_width=True, hide_index=True)
                else:
                    st.info("No vector results")

            with tab2:
                kw_results = result.get('keyword_results', [])
                if kw_results:
                    data = []
                    for r in kw_results:
                        data.append({
                            "Score": f"{r.get('score', 0):.3f}",
                            "Text": r.get('text', '')[:150] + "..." if len(r.get('text', '')) > 150 else r.get('text', '')
                        })
                    st.dataframe(data, use_container_width=True, hide_index=True)
                else:
                    st.info("No keyword results (BM25 needs exact word matches)")

            with tab3:
                graph_results = result.get('graph_results', [])
                if graph_results:
                    data = []
                    for r in graph_results:
                        relations = r.get('relations', [])
                        rel_str = ", ".join([f"{rel['target']}" for rel in relations[:3]]) if relations else "-"
                        data.append({
                            "Entity": r.get('entity', ''),
                            "Type": r.get('type', ''),
                            "Related To": rel_str
                        })
                    st.dataframe(data, use_container_width=True, hide_index=True)
                else:
                    st.info("No graph results (ingest with 'Extract entities' enabled)")

    elif search_clicked:
        st.warning("Please enter a search query")


# Footer
st.sidebar.divider()
st.sidebar.caption("Multi-Agent System v0.1")
