import streamlit as st
import pandas as pd
import altair as alt
from pathlib import Path
from io import BytesIO
import hashlib

# Page Configuration
st.set_page_config(
    page_title="Student Org Cybersecurity Assessment",
    page_icon="shield_logo.png",
    layout="wide"
)

logo_col, title_col = st.columns([1, 15])

with logo_col:
    st.image("shield_logo.png", width=90)

with title_col:
    st.title("Student Org — NIST CSF 2.0 Risk Dashboard")

st.subheader("Interactive Governance, Risk & Remediation Simulator")


# Load the workbook directly from the repository.
default_file = Path(__file__).with_name("nist_assessment.xlsx")
if not default_file.exists():
    st.error("nist_assessment.xlsx is missing from the app folder.")
    st.stop()

try:
    source = default_file.read_bytes()
    source_id = hashlib.sha256(source).hexdigest()[:16]
    raw_df = pd.read_excel(BytesIO(source), sheet_name="Assessment")
    required = ["Function", "Subcategory ID", "Subcategory Description", "Rating", "Evidence & Notes"]
    raw_df = raw_df[required].dropna(subset=["Subcategory ID"]).reset_index(drop=True)
    if raw_df.empty:
        raise ValueError("No assessment controls found.")
    ratings = pd.to_numeric(raw_df["Rating"], errors="coerce")
    if not ratings.isin([0, 1, 2, 3]).all():
        raise ValueError("Complete all control ratings with integers from 0 to 3 before loading the dashboard.")
    raw_df["Rating"] = ratings.astype(int)
    raw_df["Evidence & Notes"] = raw_df["Evidence & Notes"].fillna("").astype(str)

    # Reserve the top of the page for metrics, then read the editor first.
    metrics = st.container()
    tab1, tab2, tab3 = st.tabs(["📊 Function Chart & Heatmap", "📝 Live Editable Table", "🚨 Priority Action Items"])
    with tab2:
        st.subheader("Interactive Assessment Editor")
        st.info("Edit baseline ratings or evidence here. The dashboard updates automatically; simulated fixes do not overwrite these edits.")
        edited_df = st.data_editor(
            raw_df,
            key=f"editor_{source_id}",
            disabled=["Function", "Subcategory ID", "Subcategory Description"],
            column_config={"Rating": st.column_config.NumberColumn("Rating (0-3)", min_value=0, max_value=3, step=1, required=True)},
            use_container_width=True,
            num_rows="fixed",
        )
        st.download_button("📥 Download Updated Assessment (CSV)", edited_df.to_csv(index=False).encode("utf-8"), file_name="updated_nist_assessment.csv", mime="text/csv")
    raw_df = edited_df.copy()

    # 2. Interactive "What-If" Remediation Simulator in Sidebar
    st.sidebar.header("🎛️ 1. Remediation Simulator")
    st.sidebar.caption("Toggle controls below to simulate how fixing gaps improves overall maturity:")

    simulated_df = raw_df.copy()
    low_controls = simulated_df[simulated_df["Rating"] < 3]

    for idx, row in low_controls.iterrows():
        label = f"Remediate {row['Subcategory ID']} (Current: {row['Rating']})"
        if st.sidebar.checkbox(label, key=f"sim_{source_id}_{idx}"):
            simulated_df.at[idx, "Rating"] = 3
            simulated_df.at[idx, "Evidence & Notes"] = "✅ [SIMULATED FIX] Control upgraded to Level 3."

    # 3. Filter Controls
    st.sidebar.markdown("---")
    st.sidebar.header("🔍 2. Filter View")
    selected_function = st.sidebar.multiselect(
        "Filter by NIST Function:",
        options=simulated_df["Function"].unique(),
        default=simulated_df["Function"].unique(),
        key=f"filter_{source_id}"
    )

    filtered_df = simulated_df[simulated_df["Function"].isin(selected_function)]

    # 4. Overall Maturity Metrics with Deltas
    orig_avg = raw_df["Rating"].mean()
    sim_avg = simulated_df["Rating"].mean()
    delta_avg = sim_avg - orig_avg

    orig_pct = (raw_df["Rating"].sum() / (len(raw_df) * 3)) * 100
    sim_pct = (simulated_df["Rating"].sum() / (len(simulated_df) * 3)) * 100
    delta_pct = sim_pct - orig_pct

    col1, col2, col3 = metrics.columns(3)
    col1.metric("Controls Evaluated", len(simulated_df))
    col2.metric(
        "Average Maturity Score (0-3)", 
        f"{sim_avg:.2f}", 
        delta=f"{delta_avg:+.2f}" if delta_avg != 0 else None
    )
    col3.metric(
        "Overall Security Posture", 
        f"{sim_pct:.1f}%", 
        delta=f"{delta_pct:+.1f}%" if delta_pct != 0 else None
    )


    with tab1:
        st.subheader("Maturity Score by NIST Function")
        func_scores = filtered_df.groupby("Function")["Rating"].mean().reset_index()
        # Philippine flag-inspired blue, red and gold accents.
        function_order = ["Govern", "Identify", "Protect", "Detect", "Respond", "Recover"]
        chart = alt.Chart(func_scores).mark_bar(color="#3478D4", cornerRadiusTopLeft=3, cornerRadiusTopRight=3).encode(
            x=alt.X("Function:N", sort=function_order, axis=alt.Axis(title=None, labelAngle=0)),
            y=alt.Y("Rating:Q", scale=alt.Scale(domain=[0, 3], nice=False), axis=alt.Axis(title="Maturity score", values=[0, 0.5, 1, 1.5, 2, 2.5, 3])),
            tooltip=[alt.Tooltip("Function:N"), alt.Tooltip("Rating:Q", format=".2f")],
        )
        labels = chart.mark_text(dy=-8, color="#EAB308", fontWeight="bold").encode(text=alt.Text("Rating:Q", format=".1f"))
        st.altair_chart((chart + labels).properties(height=320), use_container_width=True)

        st.subheader("Detailed Control Assessment")
        def highlight_scores(val):
            if val == 0:
                return 'background-color: #ff9999; color: black;'
            elif val == 1:
                return 'background-color: #ffcc99; color: black;'
            elif val == 2:
                return 'background-color: #ffff99; color: black;'
            elif val == 3:
                return 'background-color: #99ff99; color: black;'
            return ''

        st.dataframe(
            filtered_df.style.map(highlight_scores, subset=["Rating"]),
            use_container_width=True
        )

    with tab3:
        st.subheader("Critical & High-Risk Gaps (Rated 0 or 1)")
        critical_gaps = simulated_df[simulated_df["Rating"] <= 1]

        if not critical_gaps.empty:
            for idx, row in critical_gaps.iterrows():
                with st.expander(f"🔴 [{row['Subcategory ID']}] {row['Subcategory Description']} — Rating: {row['Rating']}", expanded=True):
                    st.write(f"**Audit Evidence:** {row['Evidence & Notes']}")
        else:
            st.success("🎉 All critical gaps have been remediated! Every control is rated 2 or higher.")

except Exception as e:
    st.error(f"Unable to process assessment: {type(e).__name__}: {e}")
    st.info("Expected Excel sheet name: `Assessment` | Expected columns: `Function`, `Subcategory ID`, `Subcategory Description`, `Rating`, `Evidence & Notes`")
